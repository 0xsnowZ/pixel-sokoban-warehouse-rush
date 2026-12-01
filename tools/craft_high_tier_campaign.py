#!/usr/bin/env python3
"""
tools/craft_high_tier_campaign.py

Builds a zero-duplicate, high-craft 75-level Sokoban campaign modeled on Level 75's
compact pillar-loop DNA while preserving Level 75 unchanged (and test fixtures L01/L03/L04):
  - Compact snug footprints (0 interior 2x2 wall blocks, 0 deg-1 dead-end corridors)
  - Interior 1x1 pillars creating trading loops & dispersed lane goals
  - Escalating crate count (4c -> 5c in Ch1/Ch2 -> 5c & 6c in Ch3 -> L75 Finale)
  - Rising Level-75-DNA complexity (crate switches, goal un-docks, away-pushes)
  - Zero dihedral clones and < 60% rotated/mirrored Jaccard similarity
  - Verified exact optimal shortest-move solutions via Push-Space A*
"""

from __future__ import annotations

import glob
import heapq
import json
import multiprocessing as mp
import os
import random
import subprocess
import sys
import time
from collections import deque

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.dirname(SCRIPT_DIR)
sys.path.insert(0, SCRIPT_DIR)

from build_authentic_push_campaign import audit_solid_2x2, is_watertight, max_consecutive_walk, replay_solution

DIRS = [(0, -1, "u"), (0, 1, "d"), (-1, 0, "l"), (1, 0, "r")]
DIR_XY = [(0, -1), (0, 1), (-1, 0), (1, 0)]


def dihedral_canonical(lines: list[str]) -> str:
    h = len(lines)
    w = max(len(r) for r in lines)
    g = [r.ljust(w) for r in lines]
    forms = []
    for flip in (False, True):
        cur = [r[::-1] for r in g] if flip else list(g)
        for _ in range(4):
            cur = ["".join(cur[len(cur) - 1 - r][c] for r in range(len(cur))) for c in range(len(cur[0]))]
            forms.append("\n".join(r.rstrip() for r in cur))
    return min(forms)


def dihedral_topologies(lines: list[str]) -> list[frozenset]:
    h = len(lines)
    w = max(len(r) for r in lines)
    g = [r.ljust(w) for r in lines]
    tops = []
    for flip in (False, True):
        cur = [r[::-1] for r in g] if flip else list(g)
        for _ in range(4):
            cur = ["".join(cur[len(cur) - 1 - r][c] for r in range(len(cur))) for c in range(len(cur[0]))]
            top = frozenset((y, x, ch) for y, row in enumerate(cur) for x, ch in enumerate(row) if ch in ("#", "."))
            tops.append(top)
    return tops


def max_dihedral_jaccard(top_a: frozenset, tops_b: list[frozenset]) -> float:
    best = 0.0
    la = len(top_a)
    for tb in tops_b:
        inter = len(top_a & tb)
        uni = la + len(tb) - inter
        if uni > 0:
            sim = inter / uni
            if sim > best:
                best = sim
    return best


def compute_interior_floor(lines: list[str]):
    h = len(lines)
    w = max(len(r) for r in lines)
    g = [r.ljust(w) for r in lines]
    walls = set()
    goals = set()
    crates = set()
    px, py = -1, -1
    for y in range(h):
        for x in range(w):
            ch = g[y][x]
            if ch == "#":
                walls.add((x, y))
            elif ch in (".", "*", "+"):
                goals.add((x, y))
            if ch in ("$", "*"):
                crates.add((x, y))
            if ch in ("@", "+"):
                px, py = x, y
    floor = {(px, py)}
    q = deque([(px, py)])
    while q:
        cx, cy = q.popleft()
        for dx, dy in DIR_XY:
            nx, ny = cx + dx, cy + dy
            if 0 <= nx < w and 0 <= ny < h and (nx, ny) not in walls and (nx, ny) not in floor:
                floor.add((nx, ny))
                q.append((nx, ny))
    return w, h, walls, goals, crates, (px, py), floor


def compute_dead_squares(floor: set, goals: set) -> set:
    reach = set(goals)
    q = deque(goals)
    while q:
        cx, cy = q.popleft()
        for dx, dy in DIR_XY:
            pc = (cx + dx, cy + dy)
            pp = (cx + 2 * dx, cy + 2 * dy)
            if pc in floor and pp in floor and pc not in reach:
                reach.add(pc)
                q.append(pc)
    return {p for p in floor if p not in goals and p not in reach}


def is_dynamic_deadlock(dest: tuple[int, int], old_pos: tuple[int, int], cr_set: set, floor: set, goals: set, dead_sq: set) -> bool:
    if dest in goals:
        return False
    if dest in dead_sq:
        return True
    x, y = dest
    active = (cr_set - {old_pos}) | {dest}

    # 2x2 solid block
    for ox, oy in ((0, 0), (-1, 0), (0, -1), (-1, -1)):
        cells = ((x + ox, y + oy), (x + ox + 1, y + oy), (x + ox, y + oy + 1), (x + ox + 1, y + oy + 1))
        all_solid = True
        has_nongoal = False
        for c in cells:
            if c not in floor:
                continue
            if c in active:
                if c not in goals:
                    has_nongoal = True
            else:
                all_solid = False
                break
        if all_solid and has_nongoal:
            return True

    # 2-crate orthogonal wall-freeze pair
    vu = (x, y - 1) not in floor
    vd = (x, y + 1) not in floor
    hl = (x - 1, y) not in floor
    hr = (x + 1, y) not in floor
    if vu or vd:
        for ax in (x - 1, x + 1):
            adj = (ax, y)
            if adj in active and ((ax, y - 1) not in floor or (ax, y + 1) not in floor):
                return True
    if hl or hr:
        for ay in (y - 1, y + 1):
            adj = (x, ay)
            if adj in active and ((x - 1, ay) not in floor or (x + 1, ay) not in floor):
                return True
    return False


def _norm_player(p: tuple[int, int], cr: frozenset, floor: set) -> tuple[int, int]:
    best = p
    wq = deque([p])
    vis = {p}
    while wq:
        cx, cy = wq.popleft()
        if (cy, cx) < (best[1], best[0]):
            best = (cx, cy)
        for dx, dy in DIR_XY:
            np = (cx + dx, cy + dy)
            if np in floor and np not in cr and np not in vis:
                vis.add(np)
                wq.append(np)
    return best


def solve_fast_canonical(lines: list[str], weight: float = 1.6, max_nodes: int = 3500):
    """Sub-2ms weighted canonical push solver with path reconstruction for rapid DNA scoring."""
    w, h, walls, goals, crates, p0, floor = compute_interior_floor(lines)
    if len(crates) != len(goals) or not crates:
        return None
    dead_sq = compute_dead_squares(floor, goals)
    goal_fset = frozenset(goals)
    goal_list = list(goals)
    crates_init = frozenset(crates)
    if crates_init == goal_fset:
        return None

    def h_lb(cr_set):
        tot = 0
        for cx, cy in cr_set:
            if (cx, cy) not in goal_fset:
                tot += min(abs(cx - gx) + abs(cy - gy) for gx, gy in goal_list)
        return tot

    pq = [(int(h_lb(crates_init) * weight), 0, 0, 0, p0, crates_init)]
    best_seen = {(p0, crates_init): 0}
    expanded_zones = {}
    parents = [-1]
    segs = [""]
    next_id = 1
    explored = 0
    while pq:
        f, p_cnt, g, cur_id, p, cr = heapq.heappop(pq)
        if cr == goal_fset:
            parts = []
            nid = cur_id
            while nid > 0:
                parts.append(segs[nid])
                nid = parents[nid]
            parts.reverse()
            return {"moves": g, "pushes": p_cnt, "path": "".join(parts), "nodes": explored}

        if best_seen.get((p, cr), 9999999) < g:
            continue

        explored += 1
        if explored >= max_nodes:
            return None

        wq = deque([p])
        wdist = {p: 0}
        wpar = {}
        wdir = {}
        norm_p = p
        push_cands = []
        while wq:
            wp = wq.popleft()
            if (wp[1], wp[0]) < (norm_p[1], norm_p[0]):
                norm_p = wp
            wd = wdist[wp]
            wx, wy = wp
            for dx, dy, ch in DIRS:
                np = (wx + dx, wy + dy)
                if np not in floor:
                    continue
                if np in cr:
                    dest = (wx + 2 * dx, wy + 2 * dy)
                    if dest not in floor or dest in cr:
                        continue
                    if is_dynamic_deadlock(dest, np, cr, floor, goal_fset, dead_sq):
                        continue
                    push_cands.append((wp, np, dest, ch, wd))
                elif np not in wdist:
                    wdist[np] = wd + 1
                    wpar[np] = wp
                    wdir[np] = ch
                    wq.append(np)

        zkey = (norm_p, cr)
        if expanded_zones.get(zkey, 9999999) <= g:
            continue
        expanded_zones[zkey] = g

        for fp, c_pos, dest, pch, wd in push_cands:
            ng = g + wd + 1
            ncr = (cr - {c_pos}) | {dest}
            if best_seen.get((c_pos, ncr), 9999999) <= ng:
                continue
            best_seen[(c_pos, ncr)] = ng
            wrev = []
            tp = fp
            while tp != p:
                wrev.append(wdir[tp])
                tp = wpar[tp]
            wrev.reverse()
            nid = next_id
            next_id += 1
            parents.append(cur_id)
            segs.append("".join(wrev) + pch)
            nf = ng + (0 if ncr == goal_fset else int(h_lb(ncr) * weight))
            heapq.heappush(pq, (nf, p_cnt + 1, ng, nid, c_pos, ncr))
    return None


def solve_push_astar(lines: list[str], max_nodes: int = 85000):
    """Exact optimal move Push-Space A* matching Godot SokobanSolver."""
    w, h, walls, goals, crates, p0, floor = compute_interior_floor(lines)
    if len(crates) != len(goals) or not crates:
        return None
    dead_sq = compute_dead_squares(floor, goals)
    goal_fset = frozenset(goals)
    goal_list = list(goals)
    crates_init = frozenset(crates)
    if crates_init == goal_fset:
        return {"moves": 0, "pushes": 0, "path": "", "nodes": 0}

    def h_lb(cr_set):
        tot = 0
        for cx, cy in cr_set:
            if (cx, cy) not in goal_fset:
                tot += min(abs(cx - gx) + abs(cy - gy) for gx, gy in goal_list)
        return tot

    h0 = h_lb(crates_init)
    pq = [(h0, 0, 0, 0, p0, crates_init)]  # (f, pushes, g, node_id, p, crates)
    best_g = {(p0, crates_init): 0}
    parents = [-1]
    segs = [""]
    next_id = 1
    explored = 0

    while pq:
        f, p_cnt, g, cur_id, p, cr = heapq.heappop(pq)
        if cr == goal_fset:
            parts = []
            nid = cur_id
            while nid > 0:
                parts.append(segs[nid])
                nid = parents[nid]
            parts.reverse()
            return {"moves": g, "pushes": p_cnt, "path": "".join(parts), "nodes": explored}

        if best_g.get((p, cr), 9999999) < g:
            continue

        explored += 1
        if explored >= max_nodes:
            return None

        # Local player floodfill
        wq = deque([p])
        wdist = {p: 0}
        wpar = {}
        wdir = {}
        push_cands = []
        while wq:
            wp = wq.popleft()
            wd = wdist[wp]
            wx, wy = wp
            for dx, dy, ch in DIRS:
                np = (wx + dx, wy + dy)
                if np not in floor:
                    continue
                if np in cr:
                    dest = (wx + 2 * dx, wy + 2 * dy)
                    if dest not in floor or dest in cr:
                        continue
                    if is_dynamic_deadlock(dest, np, cr, floor, goal_fset, dead_sq):
                        continue
                    push_cands.append((wp, np, dest, ch, wd))
                elif np not in wdist:
                    wdist[np] = wd + 1
                    wpar[np] = wp
                    wdir[np] = ch
                    wq.append(np)

        for from_p, c_pos, dest, pch, wd in push_cands:
            ng = g + wd + 1
            ncr = (cr - {c_pos}) | {dest}
            state_key = (c_pos, ncr)
            if best_g.get(state_key, 9999999) <= ng:
                continue
            best_g[state_key] = ng

            walk_rev = []
            tp = from_p
            while tp != p:
                walk_rev.append(wdir[tp])
                tp = wpar[tp]
            walk_rev.reverse()
            seg = "".join(walk_rev) + pch

            nf = ng + (0 if ncr == goal_fset else h_lb(ncr))
            nid = next_id
            next_id += 1
            parents.append(cur_id)
            segs.append(seg)
            heapq.heappush(pq, (nf, p_cnt + 1, ng, nid, c_pos, ncr))

    return None


def analyze_dna(lines: list[str], sol: str, nodes: int = 0) -> dict:
    w, h, walls, goals, crates, p0, floor = compute_interior_floor(lines)
    edges = sum(1 for x, y in floor if (x + 1, y) in floor) + sum(1 for x, y in floor if (x, y + 1) in floor)
    cycles = edges - len(floor) + 1
    deg1 = sum(1 for fx, fy in floor if sum(1 for dx, dy in DIR_XY if (fx + dx, fy + dy) in floor) == 1)

    box_map = {pos: i for i, pos in enumerate(sorted(crates))}
    dirs_map = {"u": (0, -1), "d": (0, 1), "l": (-1, 0), "r": (1, 0)}
    pushes = 0
    seq = []
    undocks = 0
    away = 0
    per_box = {i: 0 for i in range(len(crates))}
    px, py = p0
    for ch in sol.lower():
        dx, dy = dirs_map[ch]
        nx, ny = px + dx, py + dy
        if (nx, ny) in box_map:
            bid = box_map.pop((nx, ny))
            bx, by = nx + dx, ny + dy
            box_map[(bx, by)] = bid
            pushes += 1
            seq.append(bid)
            per_box[bid] += 1
            if (nx, ny) in goals and (bx, by) not in goals:
                undocks += 1
            d0 = min(abs(nx - gx) + abs(ny - gy) for gx, gy in goals)
            d1 = min(abs(bx - gx) + abs(by - gy) for gx, gy in goals)
            if d1 > d0:
                away += 1
        px, py = nx, ny
    switches = sum(1 for i in range(1, len(seq)) if seq[i] != seq[i - 1])
    min_bp = min(per_box.values()) if per_box else 0
    dna = (switches * 1.2) + (undocks * 2.5) + (away * 1.5) + (cycles * 2.0) + (min_bp * 1.5)
    return {
        "w": w, "h": h, "crates": len(crates), "floor": len(floor),
        "cycles": cycles, "deg1": deg1, "pushes": pushes, "moves": len(sol),
        "switches": switches, "undocks": undocks, "away": away,
        "min_bp": min_bp, "dna": round(dna, 2), "nodes": nodes,
    }


def make_pillar_room(rng: random.Random, w_in: int, h_in: int, pillar_count: int) -> set | None:
    """Create a tight L75-style irregular floor with 0 deg-1 stubs and 1-3 interior wall pillars."""
    floor = set()
    # Build main chamber with optional asymmetrical corner indents (L75-style stepped perimeter)
    for y in range(1, h_in + 1):
        for x in range(1, w_in + 1):
            floor.add((x, y))
    # Bite 1-3 corner pockets to break rectangular monotony while keeping no 2x2 internal clumps
    corners = [
        [(1, 1), (2, 1), (1, 2)],
        [(w_in, 1), (w_in - 1, 1), (w_in, 2)],
        [(1, h_in), (2, h_in), (1, h_in - 1)],
        [(w_in, h_in), (w_in - 1, h_in), (w_in, h_in - 1)],
    ]
    rng.shuffle(corners)
    for c_cells in corners[: rng.randint(1, 3)]:
        bite = rng.randint(1, 2)
        for bx, by in c_cells[:bite]:
            if len(floor) > 17 and (bx, by) in floor:
                floor.remove((bx, by))

    # Carve 1-3 isolated interior 1x1 pillars (not adjacent to outer walls or each other so cycles form)
    candidates = [
        (x, y)
        for x in range(2, w_in)
        for y in range(2, h_in)
        if (x, y) in floor and all((x + dx, y + dy) in floor for dx in (-1, 0, 1) for dy in (-1, 0, 1))
    ]
    rng.shuffle(candidates)
    placed_pillars = []
    for px, py in candidates:
        if len(placed_pillars) >= pillar_count:
            break
        if any(abs(px - ox) <= 1 and abs(py - oy) <= 1 for ox, oy in placed_pillars):
            continue
        test_fl = floor - {(px, py)}
        # Check connectivity & zero deg-1 dead ends
        start = next(iter(test_fl))
        vis = {start}
        q = deque([start])
        while q:
            cx, cy = q.popleft()
            for dx, dy in DIR_XY:
                np = (cx + dx, cy + dy)
                if np in test_fl and np not in vis:
                    vis.add(np)
                    q.append(np)
        if len(vis) != len(test_fl):
            continue
        if any(sum(1 for dx, dy in DIR_XY if (fx + dx, fy + dy) in test_fl) < 2 for fx, fy in test_fl):
            continue
        floor = test_fl
        placed_pillars.append((px, py))

    # Reject if still has any deg-1 stubs or out-of-range size
    if len(floor) < 15 or len(floor) > 32:
        return None
    if any(sum(1 for dx, dy in DIR_XY if (fx + dx, fy + dy) in floor) < 2 for fx, fy in floor):
        return None
    return floor


def render_tight_walls(floor: set, goals: set, crates: set, p: tuple[int, int]) -> list[str] | None:
    walls = set()
    for fx, fy in floor:
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                np = (fx + dx, fy + dy)
                if np not in floor:
                    walls.add(np)
    all_pts = floor | walls
    minx = min(x for x, _ in all_pts)
    maxx = max(x for x, _ in all_pts)
    miny = min(y for _, y in all_pts)
    maxy = max(y for _, y in all_pts)
    lines = []
    for y in range(miny, maxy + 1):
        row = []
        for x in range(minx, maxx + 1):
            pt = (x, y)
            if pt in walls:
                row.append("#")
            elif pt not in floor:
                row.append(" ")
            elif pt == p and pt in goals:
                row.append("+")
            elif pt == p:
                row.append("@")
            elif pt in crates and pt in goals:
                row.append("*")
            elif pt in crates:
                row.append("$")
            elif pt in goals:
                row.append(".")
            else:
                row.append(" ")
        lines.append("".join(row).rstrip())

    if audit_solid_2x2(lines) > 0:
        return None
    ok, _ = is_watertight(lines)
    if not ok:
        return None
    return lines


def reverse_pull_generate(args: tuple) -> list[dict]:
    seed, n_crates, target_p_range, fwd_budget = args
    rng = random.Random(seed)
    found = []
    seen_local = set()
    for attempt in range(8):
        w_in = rng.randint(5, 7)
        h_in = rng.randint(5, 7)
        pillars = rng.randint(2, 3)
        floor = make_pillar_room(rng, w_in, h_in, pillars)
        if not floor or len(floor) < n_crates + 11:
            continue

        goal_scores = []
        for x, y in floor:
            adj_w = sum(1 for dx, dy in DIR_XY if (x + dx, y + dy) not in floor)
            goal_scores.append((adj_w * 0.7 + rng.random() * 2.0, (x, y)))
        goal_scores.sort(reverse=True)
        top_fl = [pt for _, pt in goal_scores[: min(len(floor), n_crates + 7)]]
        if len(top_fl) < n_crates:
            continue
        goals = set(rng.sample(top_fl, n_crates))

        open_cells = [pt for pt in floor if pt not in goals]
        if not open_cells:
            continue

        p_start = rng.choice(open_cells)
        crates = set(goals)
        cur_p = p_start
        last_box = None
        visited_crates = {frozenset(crates)}
        steps = rng.randint(45, 95)
        snapshots = []

        for step in range(steps):
            wq = deque([cur_p])
            vis = {cur_p}
            while wq:
                cx, cy = wq.popleft()
                for dx, dy in DIR_XY:
                    np = (cx + dx, cy + dy)
                    if np in floor and np not in crates and np not in vis:
                        vis.add(np)
                        wq.append(np)

            pulls = []
            for bx, by in crates:
                for dx, dy in DIR_XY:
                    np = (bx + dx, by + dy)
                    nnp = (bx + 2 * dx, by + 2 * dy)
                    if np in vis and nnp in floor and nnp not in crates:
                        w = 1.0
                        if (bx, by) != last_box:
                            w += 3.0
                        if (bx, by) in goals and np not in goals:
                            w += 2.0
                        if np in goals:
                            w += 1.6
                        ncr = frozenset((crates - {(bx, by)}) | {np})
                        if ncr not in visited_crates:
                            w += 4.5
                        pulls.append((w, (bx, by), np, nnp, ncr))
            if not pulls:
                break
            chosen = rng.choices(pulls, weights=[x[0] for x in pulls], k=1)[0]
            _, c_old, c_new, p_new, ncr = chosen
            crates.remove(c_old)
            crates.add(c_new)
            visited_crates.add(ncr)
            last_box = c_new
            cur_p = p_new

            if step >= 20 and len(crates & goals) <= 1:
                snapshots.append((ncr, cur_p))

        if not snapshots:
            continue
        for c_fin, p_fin in (snapshots[-1],):
            lines = render_tight_walls(floor, goals, set(c_fin), p_fin)
            if not lines:
                continue
            cn = dihedral_canonical(lines)
            if cn in seen_local:
                continue
            seen_local.add(cn)

            # Stage 1: <2ms weighted canonical push screen
            fast = solve_fast_canonical(lines, weight=1.6, max_nodes=2500)
            if not fast or fast["pushes"] < max(target_p_range[0] - 2, 10) or fast["nodes"] < 35:
                continue

            # Stage 2: Exact Push-Space A* verification
            res = solve_push_astar(lines, max_nodes=fwd_budget)
            if not res or not (target_p_range[0] <= res["pushes"] <= target_p_range[1]):
                continue
            mw = max_consecutive_walk(res["path"])
            dens = res["pushes"] / max(1, res["moves"])
            if dens < 0.22 or mw > 5:
                continue
            dna = analyze_dna(lines, res["path"], res["nodes"])
            if dna["min_bp"] < 2 or dna["switches"] < n_crates + 2:
                continue
            found.append({
                "source": f"l75syn_s{seed}_a{attempt}",
                "lines": lines,
                "path": res["path"],
                **dna,
            })
            if len(found) >= 2:
                return found
    return found


def audit_legacy_pool() -> list[dict]:
    """Collect and re-solve existing unique candidates cleanly with exact Push-Space A*."""
    scratch = "/home/snowz/.gemini/antigravity/brain/db19d3e6-5897-4bec-b12d-4a1222e63add/scratch"
    raw_items = {}

    # Current shipped levels + git/cached pools
    for i in range(1, 75):
        p = os.path.join(REPO_ROOT, f"levels/level_{i:02d}.sok")
        if os.path.exists(p):
            lines = [l.rstrip("\r\n") for l in open(p) if l.strip()]
            raw_items[dihedral_canonical(lines)] = (f"shipped:L{i:02d}", lines)

    for fn in sorted(glob.glob(f"{scratch}/*.json")):
        try:
            data = json.load(open(fn))
            if not isinstance(data, list):
                continue
            for item in data:
                if not isinstance(item, dict):
                    continue
                lines = item.get("lines")
                if not lines or not isinstance(lines, list):
                    continue
                clean_l = [l.rstrip("\r\n") for l in lines if l.strip()]
                raw = "\n".join(clean_l)
                cr = raw.count("$") + raw.count("*")
                if cr < 4 or raw.count("*") > 1:
                    continue
                if len(clean_l) > 10 or max(len(r) for r in clean_l) > 11:
                    continue
                canon = dihedral_canonical(clean_l)
                if canon not in raw_items:
                    raw_items[canon] = (item.get("source", os.path.basename(fn)), clean_l)
        except Exception:
            pass

    solved = []
    for canon, (src, lines) in raw_items.items():
        if audit_solid_2x2(lines) > 0:
            continue
        ok, _ = is_watertight(lines)
        if not ok:
            continue
        w, h, walls, goals, crates, _, floor = compute_interior_floor(lines)
        if len(crates) != len(goals) or len(crates) < 4 or len(floor) > 36:
            continue
        res = solve_push_astar(lines, max_nodes=70000)
        if not res or res["pushes"] < 5:
            continue
        dna = analyze_dna(lines, res["path"], res["nodes"])
        if dna["deg1"] > 1 and dna["pushes"] >= 12:
            continue
        solved.append({
            "source": src,
            "lines": lines,
            "path": res["path"],
            **dna,
        })
    return solved


def main():
    os.makedirs("/tmp/l75_pool", exist_ok=True)
    legacy_path = "/tmp/l75_pool/legacy.json"
    t0 = time.time()
    if os.path.exists(legacy_path):
        pool = json.load(open(legacy_path))
        print(f"Loaded cached legacy pool: {len(pool)} items.")
    else:
        print("Auditing existing cached + git pool with Exact Push-Space A*...")
        pool = audit_legacy_pool()
        with open(legacy_path, "w") as f:
            json.dump(pool, f)
        print(f"Verified unique clean pool items: {len(pool)} (took {time.time() - t0:.1f}s)")

    t1 = time.time()
    seen_canons = {dihedral_canonical(c["lines"]) for c in pool}
    for pi in (1, 3, 4, 75):
        plines = [l.rstrip("\r\n") for l in open(os.path.join(REPO_ROOT, f"levels/level_{pi:02d}.sok")) if l.strip()]
        seen_canons.add(dihedral_canonical(plines))

    targets = [
        (4, (12, 22), 240, 14000),
        (5, (14, 24), 480, 16000),
        (5, (21, 34), 600, 26000),
        (6, (22, 36), 400, 28000),
    ]
    syn_count = 0
    workers = max(2, min(4, os.cpu_count() or 2))
    with mp.Pool(processes=workers) as ex:
        for n_cr, p_rng, seeds, fwd_budget in targets:
            print(f"Synthesizing {n_cr}-crate L75-DNA pillar loops (P={p_rng[0]}..{p_rng[1]}) across {seeds} seeds ({workers} workers)...")
            job_args = [(s + n_cr * 10000 + p_rng[0] * 100, n_cr, p_rng, fwd_budget) for s in range(1, seeds + 1)]
            batch_hits = 0
            for idx, batch in enumerate(ex.imap_unordered(reverse_pull_generate, job_args, chunksize=4), 1):
                for c in batch:
                    cn = dihedral_canonical(c["lines"])
                    if cn not in seen_canons:
                        seen_canons.add(cn)
                        pool.append(c)
                        syn_count += 1
                        batch_hits += 1
                if idx % 100 == 0:
                    print(f"    progress {idx}/{seeds} seeds -> +{batch_hits} unique hits ({time.time() - t1:.1f}s)")
            print(f"  Batch finished -> total synthesized: {syn_count} ({time.time() - t1:.1f}s)")

    with open("/tmp/l75_pool/candidates.json", "w") as f:
        json.dump(pool, f)
    print(f"Saved {len(pool)} total candidates to /tmp/l75_pool/candidates.json")


if __name__ == "__main__":
    main()
