#!/usr/bin/env python3
"""
tools/evolve_l75_pool.py

Multi-core beam/SA level synthesizer that sculpts diverse compact warehouse topologies
(pillar loops + peninsula gates) into high-DNA 4-, 5-, and 6-crate puzzles modeled on Level 75.
"""

from __future__ import annotations

import json
import multiprocessing as mp
import os
import random
import sys
import time
from collections import deque

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, SCRIPT_DIR)

import craft_high_tier_campaign as ch


def build_diverse_blueprint(rng: random.Random, w_in: int, h_in: int) -> set | None:
    """Create asymmetric room silhouettes (not identical rectangles) with pillar islands."""
    fl = {(x, y) for x in range(1, w_in + 1) for y in range(1, h_in + 1)}
    # Carve 1-3 outer corner notches cleanly
    corners = [
        [(1, 1), (2, 1), (1, 2)],
        [(w_in, 1), (w_in - 1, 1), (w_in, 2)],
        [(1, h_in), (2, h_in), (1, h_in - 1)],
        [(w_in, h_in), (w_in - 1, h_in), (w_in, h_in - 1)],
    ]
    rng.shuffle(corners)
    for cc in corners[: rng.randint(1, 3)]:
        for bx, by in cc[: rng.randint(1, 2)]:
            if len(fl) > 20 and (bx, by) in fl:
                fl.remove((bx, by))

    # Add 1-2 interior 1x1 pillars or wall nibs dividing traffic into loops
    candidates = [
        (x, y)
        for (x, y) in fl
        if all((x + dx, y + dy) in fl for dx in (-1, 0, 1) for dy in (-1, 0, 1))
    ]
    rng.shuffle(candidates)
    placed = []
    for px, py in candidates:
        if len(placed) >= 2:
            break
        if any(abs(px - ox) <= 1 and abs(py - oy) <= 1 for ox, oy in placed):
            continue
        tfl = fl - {(px, py)}
        if any(sum(1 for dx, dy in ch.DIR_XY if (fx + dx, fy + dy) in tfl) < 2 for fx, fy in tfl):
            continue
        start = next(iter(tfl))
        vis = {start}
        q = deque([start])
        while q:
            cx, cy = q.popleft()
            for dx, dy in ch.DIR_XY:
                np = (cx + dx, cy + dy)
                if np in tfl and np not in vis:
                    vis.add(np)
                    q.append(np)
        if len(vis) == len(tfl):
            fl = tfl
            placed.append((px, py))

    # Optional 1-tile alcove/peninsula wall nib inside perimeter to mirror L75 bottlenecks
    edge_nibs = [
        p
        for p in fl
        if sum(1 for dx, dy in ch.DIR_XY if (p[0] + dx, p[1] + dy) not in fl) == 1
        and all((p[0] + ox, p[1] + oy) in fl or True for ox, oy in ch.DIR_XY)
    ]
    rng.shuffle(edge_nibs)
    for ex, ey in edge_nibs[:3]:
        tfl = fl - {(ex, ey)}
        if len(tfl) < 19:
            break
        if any(sum(1 for dx, dy in ch.DIR_XY if (fx + dx, fy + dy) in tfl) < 2 for fx, fy in tfl):
            continue
        start = next(iter(tfl))
        vis = {start}
        q = deque([start])
        while q:
            cx, cy = q.popleft()
            for dx, dy in ch.DIR_XY:
                np = (cx + dx, cy + dy)
                if np in tfl and np not in vis:
                    vis.add(np)
                    q.append(np)
        if len(vis) == len(tfl):
            # Test render avoids solid_2x2
            lines_t = ch.render_tight_walls(tfl, set(), set(), start)
            if lines_t is not None:
                fl = tfl
                break

    if not (19 <= len(fl) <= 32) or not placed:
        return None
    lines_check = ch.render_tight_walls(fl, set(), set(), next(iter(fl)))
    return fl if lines_check is not None else None


def is_corner(pos, fl):
    x, y = pos
    return ((x - 1, y) not in fl or (x + 1, y) not in fl) and ((x, y - 1) not in fl or (x, y + 1) not in fl)


def evolve_seed_worker(args: tuple) -> list[dict]:
    seed_lines, n_crates, rng_seed, max_iters = args
    rng = random.Random(rng_seed)

    if seed_lines is not None:
        _, _, _, g0, c0, p0, fl0 = ch.compute_interior_floor(seed_lines)
        # Optionally upgrade crate count (e.g. 4->5 or 5->6) cleanly on existing high-DNA floor
        while len(c0) < n_crates:
            cand_g = [x for x in fl0 if x not in g0]
            cand_c = [x for x in fl0 if x not in c0 and x != p0 and not is_corner(x, fl0)]
            if not cand_g or not cand_c:
                return []
            g0.add(rng.choice(cand_g))
            c0.add(rng.choice(cand_c))
    else:
        fl0 = build_diverse_blueprint(rng, rng.randint(5, 7), rng.randint(5, 7))
        if not fl0 or len(fl0) < n_crates + 12:
            return []
        non_c = [x for x in fl0 if not is_corner(x, fl0)]
        if len(non_c) < n_crates:
            return []
        g0 = set(rng.sample(list(fl0), n_crates))
        c0 = set(rng.sample(non_c, n_crates))
        while len(c0 & g0) > 1:
            c0 = set(rng.sample(non_c, n_crates))
        p0 = rng.choice([x for x in fl0 if x not in c0])

    cur_fl, cur_g, cur_c, cur_p = set(fl0), set(g0), set(c0), p0
    cur_score = -1.0
    promo_cands = {}

    for it in range(max_iters):
        fl, g, c, p = set(cur_fl), set(cur_g), set(cur_c), cur_p
        op = rng.choice(("move_c", "move_g", "move_p", "swap_cg", "shift_pillar"))
        if op == "move_p":
            opts = [x for x in fl if x not in c]
            if opts:
                p = rng.choice(opts)
        elif op == "move_c":
            opts = [x for x in fl if x not in c and x != p and not is_corner(x, fl)]
            if opts:
                old = rng.choice(list(c))
                c.remove(old)
                c.add(rng.choice(opts))
        elif op == "move_g":
            opts = [x for x in fl if x not in g]
            if opts:
                old = rng.choice(list(g))
                g.remove(old)
                g.add(rng.choice(opts))
        elif op == "swap_cg":
            if c & g:
                continue
            oc, og = rng.choice(list(c)), rng.choice(list(g))
            c.remove(oc)
            g.remove(og)
            c.add(og)
            g.add(oc)
        elif op == "shift_pillar":
            opts = [x for x in fl if x not in c and x not in g and x != p]
            if opts and len(fl) > 20:
                cand = rng.choice(opts)
                tfl = fl - {cand}
                if not any(sum(1 for dx, dy in ch.DIR_XY if (fx + dx, fy + dy) in tfl) < 2 for fx, fy in tfl):
                    q = deque([p])
                    vis = {p}
                    while q:
                        cx, cy = q.popleft()
                        for dx, dy in ch.DIR_XY:
                            np = (cx + dx, cy + dy)
                            if np in tfl and np not in vis:
                                vis.add(np)
                                q.append(np)
                    if len(vis) == len(tfl):
                        fl = tfl

        if len(c & g) > 1 or len(c) != n_crates or len(g) != n_crates:
            continue
        lines = ch.render_tight_walls(fl, g, c, p)
        if not lines:
            continue

        fast = ch.solve_fast_canonical(lines, weight=1.65, max_nodes=3600)
        if not fast or fast["pushes"] < 4:
            continue
        mw_f = ch.max_consecutive_walk(fast["path"])
        if mw_f > 6 or fast["pushes"] / max(1, fast["moves"]) < 0.19:
            continue

        dna_f = ch.analyze_dna(lines, fast["path"], fast["nodes"])
        sc = fast["pushes"] * 2.4 + dna_f["switches"] * 1.4 + dna_f["undocks"] * 3.0 + dna_f["away"] * 1.8 + dna_f["min_bp"] * 2.5
        if cur_score < 0 or sc >= cur_score or rng.random() < 0.16:
            cur_fl, cur_g, cur_c, cur_p = fl, g, c, p
            if sc > cur_score:
                cur_score = sc
        if fast["pushes"] >= 14 and mw_f <= 5 and dna_f["min_bp"] >= 2 and dna_f["switches"] >= n_crates + 2:
            cn = ch.dihedral_canonical(lines)
            promo_cands[cn] = (sc, lines)

    # Exact optimal Push-Space A* pass only on top 2 evolved champions per job!
    hits = []
    for _, lines in sorted(promo_cands.values(), reverse=True)[:2]:
        res = ch.solve_push_astar(lines, max_nodes=35000)
        if not res or res["pushes"] < 14:
            continue
        mw = ch.max_consecutive_walk(res["path"])
        if mw > 5 or res["pushes"] / max(1, res["moves"]) < 0.21:
            continue
        dna = ch.analyze_dna(lines, res["path"], res["nodes"])
        if dna["min_bp"] >= 2 and dna["switches"] >= n_crates + 2:
            hits.append({
                "source": f"evolve_{n_crates}c_s{rng_seed}",
                "lines": lines,
                "path": res["path"],
                **dna,
            })
    return hits


def main():
    t0 = time.time()
    prev_path = "/tmp/l75_pool/evolved_pool.json"
    base_pool = json.load(open(prev_path if os.path.exists(prev_path) else "/tmp/l75_pool/legacy.json"))
    # Select structurally diverse 4c and 5c seeds across DIFFERENT walls
    distinct_bases = []
    seen_w = []
    for item in sorted(base_pool, key=lambda x: (x["crates"], x["dna"] + x["pushes"]), reverse=True):
        wt0 = frozenset((y, x, "#") for y, x, ch_t in ch.dihedral_topologies(item["lines"])[0] if ch_t == "#")
        if all(ch.max_dihedral_jaccard(wt0, sw) < 0.72 for sw in seen_w):
            distinct_bases.append(item)
            wtops = [frozenset((y, x, "#") for y, x, ch_t in t if ch_t == "#") for t in ch.dihedral_topologies(item["lines"])]
            seen_w.append(wtops)

    jobs = []
    for i, item in enumerate(distinct_bases):
        if item["floor"] >= 21:
            jobs.append((item["lines"], 5, 11000 + i * 23, 55))
        if item["floor"] >= 23:
            jobs.append((item["lines"], 6, 12000 + i * 23, 55))
    # Fresh diverse procedural pillar blueprints that now actually climb from step 0!
    for s in range(36):
        jobs.append((None, 4, 16000 + s, 55))
    for s in range(54):
        jobs.append((None, 5, 17000 + s, 60))
    for s in range(30):
        jobs.append((None, 6, 18000 + s, 60))

    print(f"Launching {len(jobs)} diverse-room SA jobs across 4 CPU workers...")
    pool_map = {ch.dihedral_canonical(x["lines"]): x for x in base_pool}
    added = 0
    workers = max(2, min(4, os.cpu_count() or 2))
    with mp.Pool(processes=workers) as ex:
        for idx, batch in enumerate(ex.imap_unordered(evolve_seed_worker, jobs, chunksize=1), 1):
            for c in batch:
                cn = ch.dihedral_canonical(c["lines"])
                if cn not in pool_map or c["dna"] > pool_map[cn]["dna"]:
                    if cn not in pool_map:
                        added += 1
                    pool_map[cn] = c
            if idx % 15 == 0 or idx == len(jobs):
                all_c = list(pool_map.values())
                c5_16 = sum(1 for x in all_c if x["crates"] >= 5 and x["pushes"] >= 16)
                c6_16 = sum(1 for x in all_c if x["crates"] == 6 and x["pushes"] >= 16)
                with open("/tmp/l75_pool/evolved_pool.json", "w") as f:
                    json.dump(all_c, f)
                print(f"  Job {idx}/{len(jobs)} ({time.time() - t0:.1f}s) -> +{added} unique | 5c+(P>=16)={c5_16} | 6c(P>=16)={c6_16}")

    out_list = list(pool_map.values())
    with open("/tmp/l75_pool/evolved_pool.json", "w") as f:
        json.dump(out_list, f)
    print(f"Saved {len(out_list)} evolved unique verified levels to /tmp/l75_pool/evolved_pool.json")


if __name__ == "__main__":
    main()
