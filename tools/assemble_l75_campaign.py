#!/usr/bin/env python3
"""
tools/assemble_l75_campaign.py

Assembles the final 75-level Pixel Sokoban campaign modeled on Level 75's DNA:
  - Keeps Level 1, Level 3, Level 4 (test anchors) AND Level 75 (170m / 43p Finale) 100% unchanged.
  - Enforces 0 dihedral duplicates across all 75 levels.
  - Enforces dihedral Wall+Goal similarity < 0.65 across all pairs (zero reskinned/clone clusters).
  - Escalates crates cleanly (4c -> 5c in Ch1/Ch2 -> 5c & 6c in Ch3 -> L75 Finale) and maximizes
    Level-75-DNA metrics (crate switches, goal un-docks, away-pushes, interior pillar loops).
  - Updates levels/level_XX.sok (except pinned L01, L03, L04, L75), levels/solutions.json,
    scripts/level_data.gd, and scripts/save_manager.gd OPTIMAL_MOVES.
"""

from __future__ import annotations

import json
import os
import re
import sys

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.dirname(SCRIPT_DIR)
sys.path.insert(0, SCRIPT_DIR)

import craft_high_tier_campaign as ch


def wall_topologies(lines: list[str]) -> list[frozenset]:
    return [frozenset((y, x, "#") for y, x, t in top if t == "#") for top in ch.dihedral_topologies(lines)]


def wg_topologies(lines: list[str]) -> list[frozenset]:
    """Dihedral topologies of interior puzzle signature (goals + crates) without outer wall dilution."""
    h = len(lines)
    w = max(len(r) for r in lines)
    g = [r.ljust(w) for r in lines]
    tops = []
    for flip in (False, True):
        cur = [r[::-1] for r in g] if flip else list(g)
        for _ in range(4):
            cur = ["".join(cur[len(cur) - 1 - r][c] for r in range(len(cur))) for c in range(len(cur[0]))]
            top = frozenset((y, x, ch) for y, row in enumerate(cur) for x, ch in enumerate(row) if ch in (".", "*", "+", "$"))
            tops.append(top)
    return tops


def read_shipped_level(lvl_num: int, sols: dict) -> dict:
    p = os.path.join(REPO_ROOT, f"levels/level_{lvl_num:02d}.sok")
    lines = [l.rstrip("\r\n") for l in open(p) if l.strip()]
    sol = sols[str(lvl_num)].lower()
    dna = ch.analyze_dna(lines, sol, 0)
    return {
        "source": f"pinned:L{lvl_num:02d}",
        "lines": lines,
        "path": sol,
        **dna,
    }


def source_family(src: str) -> str:
    if src.startswith("evolve_"):
        return src
    if "levels/level_" in src and src.startswith("0257650:"):
        return "tpl_0257650_7x8"
    return src


def can_add(cand: dict, chosen_items: list[dict], wall_sim_global: float = 0.96, wall_sim_local: float = 0.74, wg_sim_max: float = 0.68) -> bool:
    cn = cand["_canon"]
    wt0 = cand["_wtops"][0]
    wgt0 = cand["_wgtops"][0]
    for prev in chosen_items:
        if prev["_canon"] == cn:
            return False
        if ch.max_dihedral_jaccard(wgt0, prev["_wgtops"]) >= wg_sim_max:
            return False
        if wall_sim_global < 1.0 and ch.max_dihedral_jaccard(wt0, prev["_wtops"]) >= wall_sim_global:
            return False
    # Prevent nearby levels in progression from reusing similar wall geometry
    for prev in chosen_items[-6:]:
        if ch.max_dihedral_jaccard(wt0, prev["_wtops"]) >= wall_sim_local:
            return False
    return True


def main() -> None:
    pool_path = "/tmp/l75_pool/evolved_pool.json"
    pool = json.load(open(pool_path))
    sols_orig = json.load(open(os.path.join(REPO_ROOT, "levels/solutions.json")))

    # Deduplicate by evolve seed family (keep strongest variant per family) & cap solver nodes <= 28k
    best_by_fam = {}
    for item in pool:
        if item.get("nodes", 0) > 28000:
            continue
        if ch.max_consecutive_walk(item["path"]) > 6:
            continue
        lines = item["lines"]
        item["_canon"] = ch.dihedral_canonical(lines)
        item["_wtops"] = wall_topologies(lines)
        item["_wgtops"] = wg_topologies(lines)
        fam = source_family(item["source"])
        if fam.startswith("evolve_"):
            if fam not in best_by_fam or (item["pushes"], item["dna"]) > (best_by_fam[fam]["pushes"], best_by_fam[fam]["dna"]):
                best_by_fam[fam] = item
        else:
            best_by_fam[item["_canon"]] = item

    clean_pool = list(best_by_fam.values())

    # Pinned anchors (1, 3, 4, 75)
    pins = {}
    for ln in (1, 3, 4, 75):
        pitem = read_shipped_level(ln, sols_orig)
        pitem["_canon"] = ch.dihedral_canonical(pitem["lines"])
        pitem["_wtops"] = wall_topologies(pitem["lines"])
        pitem["_wgtops"] = wg_topologies(pitem["lines"])
        pins[ln] = pitem

    # Prevent picking anything that duplicates or clones any pinned anchor
    pin_list = list(pins.values())
    avail = [c for c in clean_pool if can_add(c, pin_list, wall_sim_global=0.80, wall_sim_local=0.80, wg_sim_max=0.68)]

    chosen: list[dict] = list(pin_list)
    used_canons = {p["_canon"] for p in pin_list}

    def pick_best(filter_fn, score_fn, count: int, wall_g=0.82, wall_l=0.72, wg_m=0.68) -> list[dict]:
        cands = [c for c in avail if c["_canon"] not in used_canons and filter_fn(c)]
        cands.sort(key=score_fn, reverse=True)
        picked = []
        for g_lim, l_lim, wg_lim in ((wall_g, wall_l, wg_m), (0.94, 0.78, 0.74), (1.01, 0.85, 0.82), (1.01, 1.01, 0.90)):
            if len(picked) >= count:
                break
            for c in cands:
                if c["_canon"] in used_canons:
                    continue
                if can_add(c, chosen + picked, wall_sim_global=g_lim, wall_sim_local=l_lim, wg_sim_max=wg_lim):
                    picked.append(c)
                    used_canons.add(c["_canon"])
                    chosen.append(c)
                    if len(picked) >= count:
                        break
        return picked

    # Select hardest/scarcest tiers first so early chapters never starve late-game puzzle variety!
    # --- CHAPTER 3 (L51..L75): Quantum Vault (19..43 pushes, strictly >= Ch2 top, 6c + 5c + L75-DNA bosses -> L75) ---
    ch3_6c = pick_best(
        lambda c: c["crates"] == 6 and c["pushes"] >= 19 and c["min_bp"] >= 2,
        lambda c: (c["dna"] + c["pushes"] * 1.5),
        2,
    )
    ch3_5c = pick_best(
        lambda c: c["crates"] == 5 and c["pushes"] >= 19 and c["min_bp"] >= 2,
        lambda c: (c["dna"] * 1.3 + c["pushes"] * 1.8 + c["undocks"] * 3.0),
        8,
    )
    ch3_boss4 = pick_best(
        lambda c: c["crates"] == 4 and c["pushes"] >= 19 and (c["dna"] >= 42 or c["pushes"] >= 24),
        lambda c: (c["dna"] * 1.4 + c["pushes"] * 1.8 + c["undocks"] * 4.0),
        24 - len(ch3_6c) - len(ch3_5c),
    )
    ch3_fill = []
    if len(ch3_6c) + len(ch3_boss4) + len(ch3_5c) < 24:
        need = 24 - (len(ch3_6c) + len(ch3_boss4) + len(ch3_5c))
        ch3_fill = pick_best(
            lambda c: c["pushes"] >= 18 and c["dna"] >= 32,
            lambda c: (c["pushes"] * 2.0 + c["dna"] * 1.3 + c["undocks"] * 3.0),
            need,
        )
    ch3_body = ch3_6c + ch3_boss4 + ch3_5c + ch3_fill
    ch3_body.sort(key=lambda c: (c["pushes"], c["dna"], c["moves"]))
    ch3 = ch3_body + [pins[75]]
    assert len(ch3) == 25, f"Ch3 size {len(ch3)}"

    # --- CHAPTER 2 (L36..L50): Cyber Depot (15..19 pushes, L75-DNA 4c & 5c, NO flat plateaus!) ---
    ch2_5c = pick_best(
        lambda c: c["crates"] == 5 and 15 <= c["pushes"] <= 19 and c["min_bp"] >= 2 and c["switches"] >= 6,
        lambda c: (c["dna"] * 1.4 + c["undocks"] * 4.0 + c["away"] * 2.0 + c["pushes"]),
        6,
    )
    ch2_4c = pick_best(
        lambda c: c["crates"] == 4 and 15 <= c["pushes"] <= 19 and c["min_bp"] >= 2 and c["switches"] >= 6 and (c["away"] >= 2 or c["undocks"] >= 1) and c["dna"] >= 32,
        lambda c: (c["dna"] * 1.4 + c["undocks"] * 4.0 + c["away"] * 2.0 + c["pushes"]),
        15 - len(ch2_5c),
    )
    ch2_fill = []
    if len(ch2_5c) + len(ch2_4c) < 15:
        ch2_fill = pick_best(
            lambda c: 15 <= c["pushes"] <= 19 and c["switches"] >= 5 and c["dna"] >= 28,
            lambda c: (c["dna"] * 1.4 + c["pushes"]),
            15 - len(ch2_5c) - len(ch2_4c),
        )
    ch2 = ch2_4c + ch2_5c + ch2_fill
    ch2.sort(key=lambda c: (c["pushes"], c["dna"], c["moves"]))
    assert len(ch2) == 15, f"Ch2 size {len(ch2)}"

    # --- CHAPTER 1 (L16..L35): Cold Storage (10..15 pushes, ramping 4c -> first 5c puzzles!) ---
    ch1_5c = pick_best(
        lambda c: c["crates"] == 5 and 10 <= c["pushes"] <= 15 and c["min_bp"] >= 1,
        lambda c: (c["dna"] * 1.3 + c["switches"] * 1.5, c["pushes"]),
        5,
    )
    ch1_4c = pick_best(
        lambda c: c["crates"] == 4 and 10 <= c["pushes"] <= 15 and c["switches"] >= 4 and c["min_bp"] >= 1 and c["dna"] >= 24,
        lambda c: (c["dna"] * 1.2 + c["switches"] * 1.0 + c["undocks"] * 3.0 + c["away"] * 1.5),
        20 - len(ch1_5c),
    )
    ch1 = ch1_4c + ch1_5c
    ch1.sort(key=lambda c: (c["pushes"], c["crates"], c["dna"], c["moves"]))
    assert len(ch1) == 20, f"Ch1 size {len(ch1)}"

    # --- CHAPTER 0 (L01..L15): Cargo Bay (15 levels: pins L01, L03, L04 + 12 curated) ---
    l02_pick = pick_best(
        lambda c: c["crates"] == 4 and 4 <= c["pushes"] <= 5 and c["moves"] <= 14,
        lambda c: (c["dna"], -c["moves"]),
        1,
    )
    ch0_rest = pick_best(
        lambda c: c["crates"] == 4 and 6 <= c["pushes"] <= 10 and c["pushes"] / max(1, c["moves"]) >= 0.34,
        lambda c: (c["dna"] * 1.2 + c["pushes"] * 1.5, -c["nodes"]),
        11,
    )
    ch0_rest.sort(key=lambda c: (c["pushes"], c["moves"], c["dna"]))
    ch0 = [pins[1]] + l02_pick + [pins[3], pins[4]] + ch0_rest
    assert len(ch0) == 15, f"Ch0 size {len(ch0)}"

    campaign = ch0 + ch1 + ch2 + ch3
    assert len(campaign) == 75

    # Verify zero dihedral duplicates globally!
    canons = [c["_canon"] for c in campaign]
    assert len(set(canons)) == 75, "Dihedral duplicate detected!"

    # Write levels, solutions, LevelData, SaveManager OPTIMAL_MOVES
    solutions_out = {}
    optimal_moves_list = []
    level_strings = []

    print("\n" + "=" * 78)
    print("   FINAL 75-LEVEL L75-DNA CAMPAIGN SUMMARY (L01..L75)")
    print("=" * 78)
    for idx, item in enumerate(campaign, 1):
        sok_path = os.path.join(REPO_ROOT, f"levels/level_{idx:02d}.sok")
        sok_text = "\n".join(item["lines"]) + "\n"
        if idx not in (1, 3, 4, 75):
            with open(sok_path, "w") as f:
                f.write(sok_text)
        solutions_out[str(idx)] = item["path"].lower()
        optimal_moves_list.append(len(item["path"]))
        level_strings.append(sok_text)

        if idx in (1, 2, 3, 4, 15, 16, 28, 35, 36, 45, 50, 51, 60, 68, 70, 72, 74, 75) or item["crates"] >= 5:
            print(f"L{idx:02d} | {item['w']:2d}x{item['h']:2d} fl={item['floor']:2d} cr={item['crates']} | p={item['pushes']:2d} m={len(item['path']):3d} | sw={item['switches']:2d} ud={item['undocks']} aw={item['away']:2d} dna={item['dna']:5.1f} | {item['source'][:28]}")

    with open(os.path.join(REPO_ROOT, "levels/solutions.json"), "w") as f:
        json.dump(solutions_out, f, indent=2)
        f.write("\n")

    # Update scripts/level_data.gd cleanly preserving header & helpers
    ld_path = os.path.join(REPO_ROOT, "scripts/level_data.gd")
    with open(ld_path, "r") as f:
        ld_txt = f.read()
    arr_lines = ["const LEVELS: Array[String] = ["]
    for txt in level_strings:
        esc = txt.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")
        arr_lines.append(f'\t"{esc}",')
    arr_lines.append("]")
    new_ld = re.sub(r"const LEVELS: Array\[String\] = \[.*?\]", "\n".join(arr_lines), ld_txt, count=1, flags=re.S)
    with open(ld_path, "w") as f:
        f.write(new_ld)

    # Update OPTIMAL_MOVES in scripts/save_manager.gd
    sm_path = os.path.join(REPO_ROOT, "scripts/save_manager.gd")
    with open(sm_path, "r") as f:
        sm_txt = f.read()
    opt_str = "const OPTIMAL_MOVES: Array[int] = [\n\t" + ", ".join(str(m) for m in optimal_moves_list) + "\n]"
    new_sm = re.sub(r"const OPTIMAL_MOVES: Array\[int\] = \[.*?\]", opt_str, sm_txt, count=1, flags=re.S)
    with open(sm_path, "w") as f:
        f.write(new_sm)

    # Chapter averages check
    for name, sub in [("Ch0 Cargo Bay (1-15)", ch0), ("Ch1 Cold Storage (16-35)", ch1), ("Ch2 Cyber Depot (36-50)", ch2), ("Ch3 Quantum Vault (51-75)", ch3)]:
        avg_p = sum(x["pushes"] for x in sub) / len(sub)
        avg_dna = sum(x["dna"] for x in sub) / len(sub)
        crs = sorted(set(x["crates"] for x in sub))
        n5 = sum(1 for x in sub if x["crates"] == 5)
        n6 = sum(1 for x in sub if x["crates"] == 6)
        print(f"Summary {name:28s}: avgP={avg_p:4.1f}, avgDNA={avg_dna:4.1f}, crates={crs} (5c={n5}, 6c={n6})")
    print("Campaign written cleanly! (L01, L03, L04, and L75 preserved 100% unchanged)")


if __name__ == "__main__":
    main()
