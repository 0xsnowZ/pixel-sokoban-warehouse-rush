class_name SokobanSolver
extends RefCounted

## Automated BFS solver, deadlock analyzer, and hint generator for Pixel Porter levels.
## Implements PRD Section 7 offline verification pipeline & in-game hint economy:
## - Fast precomputed optimal solution lookup (0ms hint generation).
## - High-speed BFS solver using lightweight state allocations.
## - Prunes corner deadlocks and unpushable states.
## - Returns solvability status, minimum moves, minimum pushes, and solution string.

const GridLogicScript: GDScript = preload("res://scripts/grid_logic.gd")

class SolverResult:
	var is_solvable: bool = false
	var is_deadlock: bool = false
	var timed_out: bool = false
	var moves: int = 0
	var pushes: int = 0
	var solution_str: String = "" # e.g. "uurrddll"
	var states_explored: int = 0
	var time_ms: float = 0.0

	func _to_string() -> String:
		if is_solvable:
			return "SOLVABLE: %d moves, %d pushes (Explored %d states in %.2fms)" % [moves, pushes, states_explored, time_ms]
		if is_deadlock:
			return "DEADLOCK CONFIRMED (Explored %d states in %.2fms)" % [states_explored, time_ms]
		return "UNSOLVABLE or TIMED OUT (Explored %d states in %.2fms)" % [states_explored, time_ms]


static var _solutions_cache: Dictionary = {}
static var _path_states_cache: Dictionary = {}


## Loads and caches verified solutions from res://levels/solutions.json.
static func load_solutions() -> Dictionary:
	if not _solutions_cache.is_empty():
		return _solutions_cache
	var path: String = "res://levels/solutions.json"
	if FileAccess.file_exists(path):
		var f: FileAccess = FileAccess.open(path, FileAccess.READ)
		if f != null:
			var txt: String = f.get_as_text()
			f.close()
			var parsed: Variant = JSON.parse_string(txt)
			if parsed is Dictionary:
				_solutions_cache = parsed
	return _solutions_cache


## Returns the verified optimal solution string for a given level (0-indexed).
static func get_solution_for_level(level_index: int) -> String:
	var dict: Dictionary = load_solutions()
	var key: String = str(level_index + 1)
	return dict.get(key, "")


## Precomputes and caches the states along the optimal solution path.
static func get_path_states(level_index: int, level_path: String) -> Array:
	if _path_states_cache.has(level_index):
		return _path_states_cache[level_index]

	var sol_str: String = get_solution_for_level(level_index)
	if sol_str.is_empty() or level_path.is_empty():
		return []

	var sim_grid: GridLogic = GridLogicScript.new()
	if not sim_grid.load_from_file(level_path):
		return []

	var states: Array = []
	for i in range(sol_str.length()):
		var cr: Array[Vector2i] = sim_grid.get_crates()
		var enc: String = encode_state(sim_grid.player_pos, cr)
		var c_enc: String = encode_crates(cr)
		var ch: String = sol_str.substr(i, 1)
		states.append({
			"enc": enc,
			"crate_enc": c_enc,
			"player_pos": sim_grid.player_pos,
			"step_idx": i,
			"move": ch
		})
		var dir: Vector2i = Vector2i.ZERO
		match ch:
			"u": dir = Vector2i.UP
			"d": dir = Vector2i.DOWN
			"l": dir = Vector2i.LEFT
			"r": dir = Vector2i.RIGHT
		sim_grid.move(dir)

	_path_states_cache[level_index] = states
	return states


## Finds the shortest walk path of tile coordinates from start_pos to target_pos without pushing crates.
## Returns an ordered Array[Vector2i] starting after start_pos and ending at target_pos, or [] if unreachable.
static func find_player_walk_path(start_pos: Vector2i, target_pos: Vector2i, grid: GridLogic) -> Array[Vector2i]:
	var empty_path: Array[Vector2i] = []
	if grid == null or start_pos == target_pos:
		return empty_path
	if not grid.is_in_bounds(target_pos) or grid.is_wall(target_pos) or grid.is_exterior_void(target_pos) or grid.crates.has(target_pos):
		return empty_path
	var queue: Array[Vector2i] = [start_pos]
	var parent_map: Dictionary = { start_pos: start_pos }
	var head: int = 0
	var crates_map: Dictionary = grid.crates
	var found: bool = false
	while head < queue.size():
		var cur: Vector2i = queue[head]
		head += 1
		for dir in [Vector2i.UP, Vector2i.DOWN, Vector2i.LEFT, Vector2i.RIGHT]:
			var np: Vector2i = cur + dir
			if not grid.is_in_bounds(np) or grid.is_wall(np) or grid.is_exterior_void(np) or crates_map.has(np):
				continue
			if not parent_map.has(np):
				parent_map[np] = cur
				if np == target_pos:
					found = true
					break
				queue.append(np)
		if found:
			break
	if not found:
		return empty_path
	var rev_path: Array[Vector2i] = []
	var step: Vector2i = target_pos
	while step != start_pos:
		rev_path.append(step)
		step = parent_map[step]
	rev_path.reverse()
	return rev_path


## Finds the next single walk move ('u', 'd', 'l', 'r') to walk from start_pos to target_pos without pushing any crates.
## Uses a lightweight 1-agent BFS on floor tiles (< 0.05ms).
static func find_player_walk_step(start_pos: Vector2i, target_pos: Vector2i, grid: GridLogic) -> String:
	if start_pos == target_pos:
		return ""
	var queue: Array[Vector2i] = [start_pos]
	var visited: Dictionary = { start_pos: "" }
	var head: int = 0
	var dirs: Array[Dictionary] = [
		{"d": Vector2i.UP, "ch": "u"},
		{"d": Vector2i.DOWN, "ch": "d"},
		{"d": Vector2i.LEFT, "ch": "l"},
		{"d": Vector2i.RIGHT, "ch": "r"}
	]
	var crates_map: Dictionary = grid.crates
	while head < queue.size():
		var cur: Vector2i = queue[head]
		head += 1
		for d in dirs:
			var np: Vector2i = cur + d["d"]
			if not grid.is_in_bounds(np) or grid.is_wall(np) or grid.is_exterior_void(np) or crates_map.has(np):
				continue
			if not visited.has(np):
				var first_move: String = visited[cur]
				if first_move.is_empty():
					first_move = d["ch"]
				visited[np] = first_move
				if np == target_pos:
					return first_move
				queue.append(np)
	return ""


## Instantly returns the next optimal hint move character ("u", "d", "l", "r") if on the solution path or reachable from it, or "" otherwise.
static func get_next_hint(grid: GridLogic, level_index: int, level_path: String = "") -> String:
	if grid == null or grid.is_won():
		return ""

	if level_path.is_empty():
		level_path = "res://levels/level_%02d.sok" % (level_index + 1)

	var path_states: Array = get_path_states(level_index, level_path)
	if path_states.is_empty():
		return ""

	var current_crates: Array[Vector2i] = grid.get_crates()
	var current_enc: String = encode_state(grid.player_pos, current_crates)

	# 1. Exact match on optimal state sequence (instant 0ms lookup)
	for item in path_states:
		if item["enc"] == current_enc:
			return item["move"]

	# 2. Player Reachability Snap:
	# If the crate layout matches a state on the optimal path and the player merely walked to another tile,
	# guide the player via shortest walk path directly to the push position in < 0.05ms!
	var cur_crate_enc: String = encode_crates(current_crates)
	for item in path_states:
		if item.get("crate_enc", "") == cur_crate_enc:
			var target_pos: Vector2i = item["player_pos"]
			if grid.player_pos == target_pos:
				return item["move"]
			var walk_step: String = find_player_walk_step(grid.player_pos, target_pos, grid)
			if not walk_step.is_empty():
				return walk_step

	return ""


## Traces forward from the current board state up to the next meaningful crate push (or max walk cap).
## Returns: { "first_char": String, "walk_waypoints": Array[Vector2i], "has_push": bool, "push_from": Vector2i, "push_to": Vector2i, "push_dir": Vector2i, "deadlock": bool }
static func get_next_push_plan(grid: GridLogic, level_index: int, level_path: String = "", max_walk_steps: int = 12) -> Dictionary:
	var plan: Dictionary = {
		"first_char": "",
		"walk_waypoints": [] as Array[Vector2i],
		"has_push": false,
		"push_from": Vector2i.ZERO,
		"push_to": Vector2i.ZERO,
		"push_dir": Vector2i.ZERO,
		"deadlock": false
	}
	if grid == null or grid.is_won():
		return plan

	var sim: GridLogic = grid.clone() as GridLogic
	if sim == null:
		return plan

	var waypoints: Array[Vector2i] = []
	var custom_solution: String = ""
	var custom_idx: int = 0

	for step_i in range(max_walk_steps + 1):
		var move_ch: String = get_next_hint(sim, level_index, level_path)
		if move_ch.is_empty():
			if sim.has_deadlock():
				if step_i == 0:
					plan["deadlock"] = true
				break
			if custom_solution.is_empty():
				var res: SolverResult = solve(sim, 12000, 1.45, true)
				if res.is_solvable and not res.solution_str.is_empty():
					custom_solution = res.solution_str
					custom_idx = 0
				elif res.is_deadlock and step_i == 0:
					plan["deadlock"] = true
					break
				else:
					break
			if custom_idx < custom_solution.length():
				move_ch = custom_solution.substr(custom_idx, 1)
				custom_idx += 1
			else:
				break

		var dir: Vector2i = Vector2i.ZERO
		match move_ch:
			"u": dir = Vector2i.UP
			"d": dir = Vector2i.DOWN
			"l": dir = Vector2i.LEFT
			"r": dir = Vector2i.RIGHT
		if dir == Vector2i.ZERO:
			break

		if step_i == 0:
			plan["first_char"] = move_ch

		var target_tile: Vector2i = sim.player_pos + dir
		var is_push: bool = sim.has_crate(target_tile)
		if not sim.move(dir):
			break

		waypoints.append(target_tile)
		if is_push:
			plan["has_push"] = true
			plan["push_from"] = target_tile
			plan["push_to"] = target_tile + dir
			plan["push_dir"] = dir
			break

	plan["walk_waypoints"] = waypoints
	return plan


## Checks if a position is impassable boundary (wall, out of bounds, or exterior void).
static func is_blocked_tile(pos: Vector2i, grid_or_walls: Variant, w: int = 0, h: int = 0) -> bool:
	if grid_or_walls is GridLogic:
		var grid: GridLogic = grid_or_walls
		return not grid.is_in_bounds(pos) or grid.is_wall(pos) or grid.is_exterior_void(pos)
	elif grid_or_walls is Dictionary:
		var walls: Dictionary = grid_or_walls
		return pos.x < 0 or pos.x >= w or pos.y < 0 or pos.y >= h or walls.has(pos)
	return true


## Checks if a crate at pos is in a fatal corner deadlock (not on a goal and blocked in 2 perpendicular wall directions).
static func is_corner_deadlock(pos: Vector2i, grid_or_walls: Variant, goals: Dictionary = {}, w: int = 0, h: int = 0) -> bool:
	if grid_or_walls is GridLogic:
		var grid: GridLogic = grid_or_walls
		if grid.is_goal(pos):
			return false
		var wall_u: bool = is_blocked_tile(pos + Vector2i.UP, grid)
		var wall_d: bool = is_blocked_tile(pos + Vector2i.DOWN, grid)
		var wall_l: bool = is_blocked_tile(pos + Vector2i.LEFT, grid)
		var wall_r: bool = is_blocked_tile(pos + Vector2i.RIGHT, grid)
		return (wall_u and wall_l) or (wall_u and wall_r) or (wall_d and wall_l) or (wall_d and wall_r)
	elif grid_or_walls is Dictionary:
		var walls: Dictionary = grid_or_walls
		if goals.has(pos):
			return false
		var wall_u: bool = is_blocked_tile(pos + Vector2i.UP, walls, w, h)
		var wall_d: bool = is_blocked_tile(pos + Vector2i.DOWN, walls, w, h)
		var wall_l: bool = is_blocked_tile(pos + Vector2i.LEFT, walls, w, h)
		var wall_r: bool = is_blocked_tile(pos + Vector2i.RIGHT, walls, w, h)
		return (wall_u and wall_l) or (wall_u and wall_r) or (wall_d and wall_l) or (wall_d and wall_r)
	return false


## Checks if placing a crate at pos creates an unresolvable 2x2 solid block of crates and walls.
static func is_2x2_deadlock(pos: Vector2i, grid_or_walls: Variant, moving_from_or_goals: Variant = null, cr_map: Dictionary = {}, moving_from_pos: Vector2i = Vector2i(-999, -999), w: int = 0, h: int = 0) -> bool:
	var offsets: Array[Vector2i] = [
		Vector2i(0, 0),
		Vector2i(-1, 0),
		Vector2i(0, -1),
		Vector2i(-1, -1)
	]
	if grid_or_walls is GridLogic:
		var grid: GridLogic = grid_or_walls
		var moving_from: Vector2i = moving_from_or_goals if moving_from_or_goals is Vector2i else Vector2i(-999, -999)
		for off in offsets:
			var c00: Vector2i = pos + off
			var cells: Array[Vector2i] = [c00, c00 + Vector2i(1, 0), c00 + Vector2i(0, 1), c00 + Vector2i(1, 1)]
			var all_solid: bool = true
			var has_non_goal: bool = false
			for c in cells:
				if is_blocked_tile(c, grid):
					continue
				var is_cr: bool = (c == pos) or (grid.has_crate(c) and c != moving_from)
				if is_cr:
					if not grid.is_goal(c):
						has_non_goal = true
				else:
					all_solid = false
					break
			if all_solid and has_non_goal:
				return true
		return false
	elif grid_or_walls is Dictionary:
		var walls: Dictionary = grid_or_walls
		var goals: Dictionary = moving_from_or_goals if moving_from_or_goals is Dictionary else {}
		for off in offsets:
			var c00: Vector2i = pos + off
			var cells: Array[Vector2i] = [c00, c00 + Vector2i(1, 0), c00 + Vector2i(0, 1), c00 + Vector2i(1, 1)]
			var all_solid: bool = true
			var has_non_goal: bool = false
			for c in cells:
				if is_blocked_tile(c, walls, w, h):
					continue
				var is_cr: bool = (c == pos) or (cr_map.has(c) and c != moving_from_pos)
				if is_cr:
					if not goals.has(c):
						has_non_goal = true
				else:
					all_solid = false
					break
			if all_solid and has_non_goal:
				return true
		return false
	return false


## Checks if pushing a crate into pos creates a provable 2-crate orthogonal wall-freeze deadlock.
static func is_frozen_wall_pair(pos: Vector2i, grid_or_walls: Variant, goals: Dictionary = {}, cr_map: Dictionary = {}, moving_from: Vector2i = Vector2i(-999, -999), w: int = 0, h: int = 0) -> bool:
	if goals.has(pos):
		return false
	var vu: bool = is_blocked_tile(pos + Vector2i.UP, grid_or_walls, w, h)
	var vd: bool = is_blocked_tile(pos + Vector2i.DOWN, grid_or_walls, w, h)
	var hl: bool = is_blocked_tile(pos + Vector2i.LEFT, grid_or_walls, w, h)
	var hr: bool = is_blocked_tile(pos + Vector2i.RIGHT, grid_or_walls, w, h)
	if vu or vd:
		for hdir in [Vector2i.LEFT, Vector2i.RIGHT]:
			var adj: Vector2i = pos + hdir
			if adj != moving_from and cr_map.has(adj):
				if is_blocked_tile(adj + Vector2i.UP, grid_or_walls, w, h) or is_blocked_tile(adj + Vector2i.DOWN, grid_or_walls, w, h):
					return true
	if hl or hr:
		for vdir in [Vector2i.UP, Vector2i.DOWN]:
			var adj: Vector2i = pos + vdir
			if adj != moving_from and cr_map.has(adj):
				if is_blocked_tile(adj + Vector2i.LEFT, grid_or_walls, w, h) or is_blocked_tile(adj + Vector2i.RIGHT, grid_or_walls, w, h):
					return true
	return false


## Precomputes statically dead squares unreachable by backward pulling from any goal.
static func compute_dead_squares(blocked_tiles: Dictionary, goals: Dictionary, w: int, h: int) -> Dictionary:
	var dead_squares: Dictionary = {}
	if goals.is_empty():
		return dead_squares
	var reach: Dictionary = {}
	var q: Array[Vector2i] = []
	for g in goals.keys():
		if not is_blocked_tile(g, blocked_tiles, w, h):
			reach[g] = true
			q.append(g)
	var head: int = 0
	while head < q.size():
		var cur: Vector2i = q[head]
		head += 1
		for d in [Vector2i.UP, Vector2i.DOWN, Vector2i.LEFT, Vector2i.RIGHT]:
			var prev_c: Vector2i = cur + d
			var pull_p: Vector2i = prev_c + d
			if is_blocked_tile(prev_c, blocked_tiles, w, h) or is_blocked_tile(pull_p, blocked_tiles, w, h):
				continue
			if not reach.has(prev_c):
				reach[prev_c] = true
				q.append(prev_c)
	for yy in range(h):
		for xx in range(w):
			var p: Vector2i = Vector2i(xx, yy)
			if not is_blocked_tile(p, blocked_tiles, w, h) and not goals.has(p) and not reach.has(p):
				dead_squares[p] = true
	return dead_squares


## Encodes a list of crate positions into an order-independent canonical string key.
static func encode_crates(crates: Array[Vector2i]) -> String:
	var sorted_crates: Array[Vector2i] = crates.duplicate()
	sorted_crates.sort_custom(func(a: Vector2i, b: Vector2i):
		if a.y == b.y: return a.x < b.x
		return a.y < b.y
	)
	var crate_parts: PackedStringArray = []
	for c in sorted_crates:
		crate_parts.append("%d,%d" % [c.x, c.y])
	return ";".join(crate_parts)


## Encodes a state (player_pos and crates list) into a unique string key.
static func encode_state(player_pos: Vector2i, crates: Array[Vector2i]) -> String:
	return "%d,%d|%s" % [player_pos.x, player_pos.y, encode_crates(crates)]


static func _compute_manhattan_lb(crates: Array[Vector2i], goal_arr: Array[Vector2i], goals: Dictionary) -> int:
	var h_val: int = 0
	for c in crates:
		if goals.has(c):
			continue
		var best_d: int = 999999
		for g in goal_arr:
			var md: int = absi(c.x - g.x) + absi(c.y - g.y)
			if md < best_d:
				best_d = md
		h_val += best_d
	return h_val


## Solves a Sokoban level using Macro Push-Space Best-First A*.
## - Default (heuristic_weight = 1.0, canonical_player = false) preserves exact minimum move optimality.
## - Weighted canonical mode (e.g. w = 1.45, canonical_player = true) solves deep off-path boards in milliseconds.
static func solve(level_text_or_grid: Variant, max_states: int = 50000, heuristic_weight: float = 1.0, canonical_player: bool = false) -> SolverResult:
	var start_time: int = Time.get_ticks_msec()
	var grid: GridLogic

	if level_text_or_grid is GridLogic:
		grid = level_text_or_grid.clone()
	elif level_text_or_grid is String:
		grid = GridLogicScript.new()
		if not grid.load_from_text(level_text_or_grid):
			var res: SolverResult = SolverResult.new()
			res.is_solvable = false
			return res
	else:
		var res: SolverResult = SolverResult.new()
		res.is_solvable = false
		return res

	var result: SolverResult = SolverResult.new()

	if grid.is_won():
		result.is_solvable = true
		result.moves = 0
		result.pushes = 0
		result.solution_str = ""
		result.time_ms = float(Time.get_ticks_msec() - start_time)
		return result

	# Quick check if initial state has immediate deadlock
	if grid.has_deadlock():
		result.is_solvable = false
		result.is_deadlock = true
		result.time_ms = float(Time.get_ticks_msec() - start_time)
		return result

	var walls: Dictionary = grid.walls
	var goals: Dictionary = grid.goals
	var w: int = grid.width
	var h: int = grid.height
	var blocked_tiles: Dictionary = walls.duplicate()
	if not grid.interior_floor.is_empty():
		for yy in range(h):
			for xx in range(w):
				var tpos: Vector2i = Vector2i(xx, yy)
				if not walls.has(tpos) and grid.is_exterior_void(tpos):
					blocked_tiles[tpos] = true

	var dead_squares: Dictionary = grid.dead_squares if (not grid.dead_squares.is_empty() or goals.is_empty()) else compute_dead_squares(blocked_tiles, goals, w, h)
	var goal_arr: Array[Vector2i] = []
	for gk in goals.keys():
		goal_arr.append(gk)

	var init_crates: Array[Vector2i] = grid.get_crates()
	var init_h: int = _compute_manhattan_lb(init_crates, goal_arr, goals)
	var init_f: int = int(ceilf(float(init_h) * heuristic_weight))

	var node_p: Array[Vector2i] = [grid.player_pos]
	var node_c: Array = [init_crates]
	var node_g: Array[int] = [0]
	var node_push: Array[int] = [0]
	var node_parent: Array[int] = [-1]
	var node_seg: Array[String] = [""]
	var node_won: Array[bool] = [false]

	var buckets: Dictionary = {} # int f_score -> Array[int]
	buckets[init_f] = [0]
	var min_f: int = init_f
	var max_f_seen: int = init_f
	var queued_count: int = 1

	var best_g: Dictionary = {}
	var expanded_zones: Dictionary = {}
	var dirs: Array[Dictionary] = [
		{"d": Vector2i.UP, "ch": "u"},
		{"d": Vector2i.DOWN, "ch": "d"},
		{"d": Vector2i.LEFT, "ch": "l"},
		{"d": Vector2i.RIGHT, "ch": "r"}
	]

	while queued_count > 0:
		while not buckets.has(min_f) or (buckets[min_f] as Array).is_empty():
			min_f += 1
			if min_f > max_f_seen:
				break
		if min_f > max_f_seen:
			break

		var bucket: Array = buckets[min_f]
		var cur_idx: int = int(bucket.pop_back())
		if bucket.is_empty():
			buckets.erase(min_f)
		queued_count -= 1

		if node_won[cur_idx]:
			var segs: Array[String] = []
			var par: int = cur_idx
			while par > 0:
				segs.append(node_seg[par])
				par = node_parent[par]
			segs.reverse()
			result.is_solvable = true
			result.moves = node_g[cur_idx]
			result.pushes = node_push[cur_idx]
			result.solution_str = "".join(segs)
			result.time_ms = float(Time.get_ticks_msec() - start_time)
			return result

		result.states_explored += 1
		if result.states_explored >= max_states:
			result.timed_out = true
			break

		var p: Vector2i = node_p[cur_idx]
		var cr: Array[Vector2i] = node_c[cur_idx]
		var g_cost: int = node_g[cur_idx]
		var push_cost: int = node_push[cur_idx]

		var cr_map: Dictionary = {}
		for c in cr:
			cr_map[c] = true

		# Local empty-floor BFS from player_pos to find all reachable push positions & exact shortest walk lengths
		var walk_q: Array[Vector2i] = [p]
		var walk_dist: Dictionary = {p: 0}
		var walk_parent: Dictionary = {}
		var walk_dir_ch: Dictionary = {}
		var w_head: int = 0
		var norm_p: Vector2i = p
		var reachable_push_targets: Array[Dictionary] = []

		while w_head < walk_q.size():
			var wp: Vector2i = walk_q[w_head]
			w_head += 1
			if canonical_player:
				if wp.y < norm_p.y or (wp.y == norm_p.y and wp.x < norm_p.x):
					norm_p = wp
			var wd: int = walk_dist[wp]
			for d in dirs:
				var dir: Vector2i = d["d"]
				var ch: String = d["ch"]
				var np: Vector2i = wp + dir
				if is_blocked_tile(np, blocked_tiles, w, h):
					continue
				if cr_map.has(np):
					var nnp: Vector2i = np + dir
					if is_blocked_tile(nnp, blocked_tiles, w, h) or cr_map.has(nnp):
						continue
					if dead_squares.has(nnp) or is_corner_deadlock(nnp, blocked_tiles, goals, w, h):
						continue
					if is_2x2_deadlock(nnp, blocked_tiles, goals, cr_map, np, w, h):
						continue
					if is_frozen_wall_pair(nnp, blocked_tiles, goals, cr_map, np, w, h):
						continue
					reachable_push_targets.append({
						"from_p": wp,
						"crate": np,
						"dest": nnp,
						"ch": ch,
						"wdist": wd
					})
				elif not walk_dist.has(np):
					walk_dist[np] = wd + 1
					walk_parent[np] = wp
					walk_dir_ch[np] = ch
					walk_q.append(np)

		if canonical_player:
			var zone_enc: String = encode_state(norm_p, cr)
			if expanded_zones.get(zone_enc, 9999999) <= g_cost:
				continue
			expanded_zones[zone_enc] = g_cost
		else:
			var exact_enc: String = encode_state(p, cr)
			if cur_idx > 0 and best_g.get(exact_enc, 9999999) < g_cost:
				continue
			best_g[exact_enc] = g_cost

		for pt in reachable_push_targets:
			var crate_pos: Vector2i = pt["crate"]
			var nnp: Vector2i = pt["dest"]
			var from_p: Vector2i = pt["from_p"]
			var push_ch: String = pt["ch"]
			var new_g: int = g_cost + int(pt["wdist"]) + 1
			var new_push: int = push_cost + 1

			var ncr: Array[Vector2i] = cr.duplicate()
			var idx: int = ncr.find(crate_pos)
			ncr[idx] = nnp

			var won: bool = true
			for c in ncr:
				if not goals.has(c):
					won = false
					break

			var walk_rev: PackedStringArray = []
			var trace_p: Vector2i = from_p
			while trace_p != p:
				walk_rev.append(walk_dir_ch[trace_p])
				trace_p = walk_parent[trace_p]
			walk_rev.reverse()
			var edge_seg: String = "".join(walk_rev) + push_ch

			if won and (canonical_player or heuristic_weight > 1.01):
				var segs: Array[String] = [edge_seg]
				var par: int = cur_idx
				while par > 0:
					segs.append(node_seg[par])
					par = node_parent[par]
				segs.reverse()
				result.is_solvable = true
				result.moves = new_g
				result.pushes = new_push
				result.solution_str = "".join(segs)
				result.time_ms = float(Time.get_ticks_msec() - start_time)
				return result

			if not won:
				var next_enc: String = encode_state(crate_pos, ncr)
				if best_g.get(next_enc, 9999999) <= new_g:
					continue
				best_g[next_enc] = new_g

			var h_rem: int = 0 if won else _compute_manhattan_lb(ncr, goal_arr, goals)
			var f_val: int = new_g + (0 if won else int(ceilf(float(h_rem) * heuristic_weight)))
			if f_val < min_f:
				min_f = f_val
			if f_val > max_f_seen:
				max_f_seen = f_val

			var new_idx: int = node_p.size()
			node_p.append(crate_pos)
			node_c.append(ncr)
			node_g.append(new_g)
			node_push.append(new_push)
			node_parent.append(cur_idx)
			node_seg.append(edge_seg)
			node_won.append(won)

			if not buckets.has(f_val):
				buckets[f_val] = []
			(buckets[f_val] as Array).append(new_idx)
			queued_count += 1

	result.is_solvable = false
	if not result.timed_out:
		result.is_deadlock = true
	result.time_ms = float(Time.get_ticks_msec() - start_time)
	return result
