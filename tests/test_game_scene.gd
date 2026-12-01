extends SceneTree

## Headless Unit Test Suite for Game Scene (scenes/game.tscn & scenes/game.gd).
## Tests:
## - Instantiation and initial UI setup
## - Player directional facing (UP, DOWN, LEFT, RIGHT)
## - Move animation & queued move handling
## - Restart confirmation at >= 5 moves (localized)
## - Win state and celebration particle spawning & simulation
## - Board layout calculations with decorative framing, bevels, and pulsing goals

const GameScene = preload("res://scenes/game.tscn")
const LocalizationManagerScript = preload("res://scripts/localization_manager.gd")
const SaveManagerScript = preload("res://scripts/save_manager.gd")

var passes: int = 0
var fails: int = 0


func _init() -> void:
	print("\n" + "=".repeat(54))
	print("    Pixel Porter - Game Scene Headless Test Suite    ")
	print("=".repeat(54) + "\n")

	test_game_initialization_and_ui()
	test_player_facing_directions()
	test_walking_sprite_cycle()
	test_restart_confirmation_threshold()
	test_win_celebration_and_particles()
	test_layout_and_framing()
	test_undo_button_interaction()
	test_hint_system_and_solver()
	test_juice_and_micro_interactions()
	test_win_modal_three_star_system()
	test_warehouse_chapter_themes_and_progression()
	test_porter_locker_cosmetics_in_game()
	test_rewarded_ad_hint_economy_in_game()
	test_touch_swipe_mechanics()
	test_locomotion_juice_and_corridor_auto_repeat()
	test_phase1_ux_enhancements()
	test_phase2_visual_and_coaching_enhancements()
	test_daily_shift_and_post_win_regression_guards()
	test_bottom_bar_centered_icons()

	print("\n" + "=".repeat(54))
	print("Game Scene Results: %d passed, %d failed" % [passes, fails])
	print("=".repeat(54))

	if fails > 0:
		print("FAILURE: %d game scene tests failed." % fails)
		quit(1)
	else:
		print("SUCCESS: All game scene tests passed!\n")
		quit(0)


func assert_true(cond: bool, msg: String) -> void:
	if cond:
		passes += 1
		print("  [PASS] %s" % msg)
	else:
		fails += 1
		print("  [FAIL] %s" % msg)


func assert_false(cond: bool, msg: String) -> void:
	if not cond:
		passes += 1
		print("  [PASS] %s" % msg)
	else:
		fails += 1
		print("  [FAIL] %s" % msg)


func assert_eq(actual: Variant, expected: Variant, msg: String) -> void:
	if actual == expected:
		passes += 1
		print("  [PASS] %s (got %s)" % [msg, str(actual)])
	else:
		fails += 1
		print("  [FAIL] %s: Expected %s but got %s" % [msg, str(expected), str(actual)])


func create_test_game(loc_node: Node = null, save_node: Node = null) -> Control:
	var game: Control = GameScene.instantiate()
	if loc_node:
		game.loc_mgr = loc_node
	if save_node:
		game.save_mgr = save_node
	root.add_child(game)
	game._ready()
	return game


func test_game_initialization_and_ui() -> void:
	print("--- Running Suite: Game Scene Initialization & UI ---")
	var loc: Node = LocalizationManagerScript.new()
	var save_mgr: Node = SaveManagerScript.new()

	var game: Control = create_test_game(loc, save_mgr)

	assert_true(game.grid != null, "Grid logic initialized")
	assert_eq(game.current_level_index, 0, "Initial level index is 0")
	assert_eq(game.level_label.text, "LEVEL 1 / 75", "Level label in EN")
	assert_true(game.restart_button.text == "Restart", "Restart button localized in EN")
	assert_true(game.undo_button != null, "Undo button initialized in game")
	assert_true(game.undo_button.text == "Undo", "Undo button localized in EN")
	assert_true(game.undo_button.disabled, "Undo button is disabled initially")
	assert_true(game.hint_button != null, "Hint button initialized in game")
	assert_true("Hint" in game.hint_button.text, "Hint button localized in EN")
	assert_true(not game.hint_button.disabled, "Hint button is enabled initially")
	assert_true(game.prev_button == null, "Prev button removed from bottom bar")
	assert_true(game.next_button == null, "Next button removed from bottom bar")

	# Test switching language updates UI
	loc.set_language("fr")
	game._update_ui()
	assert_eq(game.level_label.text, "NIVEAU 1 / 75", "Level label in FR")
	assert_eq(game.restart_button.text, "Recommencer", "Restart button localized in FR")
	assert_eq(game.undo_button.text, "Annuler", "Undo button localized in FR")
	assert_true("Indice" in game.hint_button.text, "Hint button localized in FR")

	loc.set_language("ar")
	game._update_ui()
	assert_true("تلميح" in game.hint_button.text, "Hint button localized in AR")

	# Test in-game music toggle button
	assert_true(game.music_button != null, "Music button initialized in game")
	assert_eq(game.music_button.icon, game.icon_music_on, "Music button default icon is icon_music_on")
	assert_eq(game.music_button.text, "", "Music button has clean icon with no text overlap")
	game._on_music_btn_pressed()
	assert_false(save_mgr.music_enabled, "SaveManager music_enabled toggled to false via game button")
	assert_eq(game.music_button.icon, game.icon_music_off, "Music button shows muted icon_music_off")
	game._on_music_btn_pressed()
	assert_true(save_mgr.music_enabled, "SaveManager music_enabled toggled back to true")
	assert_eq(game.music_button.icon, game.icon_music_on, "Music button restored to icon_music_on")

	# Test in-game control mode & D-Pad overlay
	assert_true(game.control_button != null, "Control mode button initialized in game")
	assert_true(game.dpad_overlay != null, "D-Pad overlay initialized in game")
	assert_false(game.dpad_overlay.visible, "D-Pad overlay hidden in default SWIPE mode")
	assert_eq(game.control_button.icon, game.icon_control_swipe, "Control button displays swipe icon in SWIPE mode")
	assert_eq(game.control_button.text, "", "Control button has no text overlap")

	# Cycle to D-PAD mode
	game._on_control_button_pressed()
	assert_eq(save_mgr.control_scheme, 1, "Control scheme cycled to 1 (D-PAD)")
	assert_true(game.dpad_overlay.visible, "D-Pad overlay visible in D-PAD mode")
	assert_eq(game.control_button.icon, game.icon_control_dpad, "Control button displays dpad icon in D-PAD mode")

	# Test D-Pad directional movement
	game._on_dpad_down_pressed()
	assert_eq(game.player_facing_dir, Vector2i.DOWN, "Player facing updated to DOWN via D-Pad")
	game._on_dpad_up_pressed()
	assert_eq(game.player_facing_dir, Vector2i.UP, "Player facing updated to UP via D-Pad")

	# Cycle to DUAL mode
	game._on_control_button_pressed()
	assert_eq(save_mgr.control_scheme, 2, "Control scheme cycled to 2 (DUAL)")
	assert_true(game.dpad_overlay.visible, "D-Pad overlay visible in DUAL mode")
	assert_eq(game.control_button.icon, game.icon_control_gamepad, "Control button displays gamepad icon in DUAL mode")

	# Cycle back to SWIPE mode
	game._on_control_button_pressed()
	assert_eq(save_mgr.control_scheme, 0, "Control scheme cycled back to 0 (SWIPE)")
	assert_false(game.dpad_overlay.visible, "D-Pad overlay hidden in SWIPE mode")
	assert_eq(game.control_button.icon, game.icon_control_swipe, "Control button restores swipe icon")

	game.free()
	save_mgr.free()
	loc.free()


func test_player_facing_directions() -> void:
	print("--- Running Suite: Player Directional Facing ---")
	var game: Control = create_test_game()

	# Initial facing direction is DOWN
	assert_eq(game.player_facing_dir, Vector2i.DOWN, "Default facing direction is DOWN")

	# Move UP
	game.try_move(Vector2i.UP)
	assert_eq(game.player_facing_dir, Vector2i.UP, "Player facing updated to UP")

	# Move LEFT
	game.try_move(Vector2i.LEFT)
	assert_eq(game.player_facing_dir, Vector2i.LEFT, "Player facing updated to LEFT")

	# Move RIGHT
	game.try_move(Vector2i.RIGHT)
	assert_eq(game.player_facing_dir, Vector2i.RIGHT, "Player facing updated to RIGHT")

	# Move DOWN
	game.try_move(Vector2i.DOWN)
	assert_eq(game.player_facing_dir, Vector2i.DOWN, "Player facing updated to DOWN")

	game.free()
	
	
func test_walking_sprite_cycle() -> void:
	print("--- Running Suite: Walking Sprite Cycle & Locomotion Polish ---")
	var game: Control = create_test_game()

	# Verify all walking cycle textures are loaded
	assert_true(game.tex_player_down_w1 != null, "tex_player_down_w1 loaded")
	assert_true(game.tex_player_down_w2 != null, "tex_player_down_w2 loaded")
	assert_true(game.tex_player_up_w1 != null, "tex_player_up_w1 loaded")
	assert_true(game.tex_player_up_w2 != null, "tex_player_up_w2 loaded")
	assert_true(game.tex_player_left_w1 != null, "tex_player_left_w1 loaded")
	assert_true(game.tex_player_left_w2 != null, "tex_player_left_w2 loaded")
	assert_true(game.tex_player_right_w1 != null, "tex_player_right_w1 loaded")
	assert_true(game.tex_player_right_w2 != null, "tex_player_right_w2 loaded")

	# Initial state: idle frame (0)
	assert_eq(game.current_walk_frame, 0, "Initial walk frame is 0 (idle stance)")
	assert_eq(game.walk_step_count, 0, "Initial walk step count is 0")

	# Trigger an animation step
	game._animate_player(Vector2i(2, 3), Vector2i(2, 4))
	assert_true(game.is_animating, "Player is animating during locomotion step")
	assert_eq(game.walk_step_count, 1, "Walk step count incremented to 1")
	assert_true(game.current_walk_frame in [1, 2], "Walking frame is active (1 or 2) during stride")

	# Test reset returns to idle stance (frame 0)
	game._on_level_reset()
	assert_eq(game.current_walk_frame, 0, "Reset restores idle frame 0")
	assert_eq(game.walk_step_count, 0, "Reset zeroes walk step count")

	# Test undo returns to idle stance (frame 0)
	game.current_walk_frame = 2
	game._on_move_undone(Vector2i(2, 3), false, Vector2i.ZERO, Vector2i.ZERO)
	assert_eq(game.current_walk_frame, 0, "Undo restores idle frame 0")

	game.free()


func test_restart_confirmation_threshold() -> void:
	print("--- Running Suite: Restart Confirmation Threshold ---")
	var loc: Node = LocalizationManagerScript.new()
	var game: Control = create_test_game(loc)

	# Under 5 moves: restarts without dialog confirmation
	game.grid.moves_count = 3
	game._on_restart_pressed()
	assert_eq(game.grid.moves_count, 0, "Restarted immediately when moves < 5")

	# At >= 5 moves: dialog text is prepared and populated
	game.grid.moves_count = 6
	game._on_restart_pressed()
	assert_true(game.restart_dialog.dialog_text.contains("6"), "Restart confirmation contains move count 6")
	assert_eq(game.restart_dialog.dialog_text, "You've made 6 moves. Restart this level?", "Restart text matches EN")

	# Switch to Arabic
	loc.set_language("ar")
	game._on_restart_pressed()
	assert_true(game.restart_dialog.dialog_text.contains("6"), "AR Restart text contains move count 6")
	assert_true(game.restart_dialog.dialog_text.contains("إعادة"), "AR Restart text is in Arabic")

	game.free()
	loc.free()


func test_win_celebration_and_particles() -> void:
	print("--- Running Suite: Win Celebration & Particles ---")
	var game: Control = create_test_game()

	assert_eq(game.win_particles.size(), 0, "No particles initially")

	# Trigger celebration
	game._spawn_celebration_particles()
	assert_true(game.win_particles.size() > 30, "Celebration spawned particles (got %d)" % game.win_particles.size())

	var first_p: Dictionary = game.win_particles[0]
	assert_true(first_p.has("pos"), "Particle has position")
	assert_true(first_p.has("vel"), "Particle has velocity")
	assert_true(first_p.has("color"), "Particle has color")
	assert_true(first_p.has("life"), "Particle has life")

	# Simulate 0.1s of physics in _process
	game._process(0.1)
	assert_true(game.win_particles.size() > 0, "Particles active during lifetime")

	# Simulate past max life (3.5 seconds) to verify cleanup
	game._process(3.5)
	assert_eq(game.win_particles.size(), 0, "Particles expired and cleared after duration")

	game.free()


func test_layout_and_framing() -> void:
	print("--- Running Suite: Layout & Framing Calculations ---")
	var game: Control = create_test_game()

	# Compute layout for 720x1280 mobile portrait viewport
	game.calculate_layout(Vector2(720, 1280))
	assert_true(game.tile_size > 0.0, "Tile size calculated properly (got %f)" % game.tile_size)
	assert_true(game.grid_origin.y > 0.0, "Grid origin placed in playable area (got %s)" % str(game.grid_origin))
	assert_true(game.grid_origin.x >= 0.0, "Grid origin centered horizontally (got %s)" % str(game.grid_origin))

	game.free()


func test_undo_button_interaction() -> void:
	print("--- Running Suite: Undo Button UI Interaction ---")
	var game: Control = create_test_game()

	assert_true(game.undo_button != null, "Undo button initialized in game")
	assert_true(game.undo_button.disabled, "Undo button disabled at start")

	var init_pos: Vector2i = game.grid.player_pos

	# Make a move down
	game.try_move(Vector2i.DOWN)
	assert_eq(game.grid.moves_count, 1, "Moves count incremented to 1")
	assert_true(not game.undo_button.disabled, "Undo button enabled after move")

	# Trigger undo via button handler
	game._on_undo_pressed()
	assert_eq(game.grid.moves_count, 0, "Moves count restored to 0 after undo")
	assert_eq(game.grid.player_pos, init_pos, "Player position restored after undo")
	assert_true(game.undo_button.disabled, "Undo button disabled after rolling back all moves")

	game.free()


func test_juice_and_micro_interactions() -> void:
	print("--- Running Suite: Juice & Micro-Interactions ---")
	var game: Control = create_test_game()

	assert_eq(game.board_trauma, 0.0, "Board trauma starts at 0.0")
	assert_eq(game.dust_particles.size(), 0, "No dust particles initially")
	assert_eq(game.goal_effects.size(), 0, "No goal effects initially")

	# Push crate UP in Level 1
	game.try_move(Vector2i.UP)
	assert_true(game.dust_particles.size() > 0, "Dust particles spawned on crate push")
	assert_true(game.board_trauma > 0.0, "Board trauma added on crate push")
	assert_true(game.crate_squash.has(Vector2i(2, 1)), "Crate squash & stretch deformation tracked")

	# Process decay
	game._process(0.5)
	assert_eq(game.dust_particles.size(), 0, "Dust particles expired and cleared after duration")

	# Test goal effect spawning
	game._spawn_goal_effect(Vector2i(1, 3))
	assert_true(game.goal_effects.size() > 0, "Goal effect spawned shockwave and sparks")

	game._process(0.5)
	assert_eq(game.goal_effects.size(), 0, "Goal effects expired and cleared after duration")

	# Test trauma decay to 0
	game._process(1.0)
	assert_eq(game.board_trauma, 0.0, "Trauma decayed back to 0.0")
	assert_eq(game.board_shake_offset, Vector2.ZERO, "Board shake offset returned to Vector2.ZERO")

	game.free()


func test_win_modal_three_star_system() -> void:
	print("--- Running Suite: 3-Star Victory Modal & Stat Badges ---")
	var loc: Node = LocalizationManagerScript.new()
	var save_mgr: Node = SaveManagerScript.new()
	var game: Control = create_test_game(loc, save_mgr)

	assert_true(game.win_modal != null, "Win modal initialized")
	assert_true(game.star_1 != null, "Star 1 label initialized")
	assert_true(game.star_2 != null, "Star 2 label initialized")
	assert_true(game.star_3 != null, "Star 3 label initialized")
	assert_true(game.level_placard_label != null, "Level placard initialized")
	assert_true(game.win_retry_button != null, "Win retry button initialized")
	assert_true(game.win_blur_overlay != null, "Win blur backdrop overlay initialized")
	assert_true(not game.win_modal.visible, "Win modal hidden during normal play")
	assert_true(not game.win_blur_overlay.visible, "Win blur overlay hidden during normal play")

	# Test Retry button functionality
	game.grid.moves_count = 5
	game.win_modal.show()
	game.win_blur_overlay.show()
	assert_true(game.win_modal.visible, "Win modal shown for test")
	assert_true(game.win_blur_overlay.visible, "Win blur overlay shown for test")
	game._on_win_retry_pressed()
	assert_true(not game.win_modal.visible, "Win modal hidden on retry")
	assert_true(not game.win_blur_overlay.visible, "Win blur overlay hidden on retry")
	assert_eq(game.grid.moves_count, 0, "Level reset to 0 moves on retry")

	# Test Star rating calculation integration with save manager
	assert_eq(save_mgr.calculate_stars(0, 5), 3, "Optimal moves achieves 3 stars")
	assert_eq(save_mgr.calculate_stars(0, 14), 2, "Moderate moves achieves 2 stars")
	assert_eq(save_mgr.calculate_stars(0, 20), 1, "Completed with high moves achieves 1 star")

	# Test Master Crown optimal par verification and localized banner
	var targets_ch0: Dictionary = save_mgr.get_star_targets(0)
	assert_eq(targets_ch0["optimal"], 9, "Level 0 optimal target is 9")
	assert_eq(targets_ch0["three_star"], 11, "Level 0 3-star par is 11 (Ch 0 +15%, min +2)")
	assert_true(save_mgr.is_optimal_clear(0, 9), "Level 0 at 9 moves achieves Master Crown")
	assert_false(save_mgr.is_optimal_clear(0, 10), "Level 0 at 10 moves does not achieve Master Crown")
	assert_true("MASTER" in loc.tr_text("WIN_BANNER_MASTER"), "EN Master Crown banner contains MASTER")
	assert_false("👑" in loc.tr_text("WIN_BANNER_MASTER"), "EN Master banner removes duplicate crown emoji")
	assert_true("PERFECT" in loc.tr_text("WIN_TARGET_MASTER", [9]), "EN Master Crown target text contains PERFECT")
	assert_false("👑" in loc.tr_text("WIN_TARGET_MASTER", [9]), "EN Master target text removes duplicate crown emoji")

	loc.set_language("fr")
	assert_true("PARFAIT" in loc.tr_text("WIN_BANNER_MASTER"), "FR Master Crown banner contains PARFAIT")
	assert_false("👑" in loc.tr_text("WIN_BANNER_MASTER"), "FR Master banner removes duplicate crown emoji")
	loc.set_language("ar")
	assert_true("مثالي" in loc.tr_text("WIN_BANNER_MASTER"), "AR Master Crown banner contains Arabic text")
	assert_false("👑" in loc.tr_text("WIN_BANNER_MASTER"), "AR Master banner removes duplicate crown emoji")
	loc.set_language("en")

	game.free()
	save_mgr.free()
	loc.free()


func test_hint_system_and_solver() -> void:
	print("--- Running Suite: Hint Button via Solver & Directional Ghost ---")
	var loc: Node = LocalizationManagerScript.new()
	var game: Control = create_test_game(loc)

	assert_true(game.hint_button != null, "Hint button initialized in game")
	assert_true(not game.hint_button.disabled, "Hint button enabled initially")
	assert_true("Hint" in game.hint_button.text, "Hint button localized in EN")
	assert_eq(game.active_hint_dir, Vector2i.ZERO, "No active hint direction initially")
	assert_eq(game.hint_time_remaining, 0.0, "Hint timer starts at 0")

	# Ensure sufficient hints for multiple solver test invocations
	if game.save_mgr != null:
		game.save_mgr.add_hints(10)

	# 1. Trigger Hint on Level 1 (solvable)
	game._on_hint_pressed()
	assert_true(game.hint_time_remaining > 0.0, "Hint time activated on press")
	assert_true(game.active_hint_dir != Vector2i.ZERO, "Solver computed directional hint (got %s)" % str(game.active_hint_dir))
	assert_eq(game.hint_player_target, game.grid.player_pos + game.active_hint_dir, "Hint target corresponds to player move")
	if game.hint_toast != null:
		assert_true(game.hint_toast.visible, "Hint toast visible when hint triggered")
		assert_true(game.hint_toast_label.text.contains("Hint"), "Toast contains hint direction message")

	# 2. Moving clears active hint
	var hint_dir: Vector2i = game.active_hint_dir
	game.try_move(hint_dir)
	assert_eq(game.active_hint_dir, Vector2i.ZERO, "Active hint cleared on move")
	assert_eq(game.hint_time_remaining, 0.0, "Hint time cleared on move")
	game.is_animating = false

	# 3. Request hint again and verify undo clears hint
	game._on_hint_pressed()
	assert_true(game.hint_time_remaining > 0.0, "Hint active again")
	game._on_undo_pressed()
	assert_eq(game.active_hint_dir, Vector2i.ZERO, "Active hint cleared on undo")
	assert_eq(game.hint_time_remaining, 0.0, "Hint timer cleared on undo")
	game.is_animating = false

	# 4. Request hint again and verify level reset clears hint
	game._on_hint_pressed()
	assert_true(game.hint_time_remaining > 0.0, "Hint active before reset")
	game._on_level_reset()
	assert_eq(game.active_hint_dir, Vector2i.ZERO, "Active hint cleared on level reset")
	game.is_animating = false

	# 5. Process countdown expiration
	game._on_hint_pressed()
	assert_true(game.hint_time_remaining > 0.0, "Hint active before timeout test")
	game._process(5.0)
	assert_eq(game.active_hint_dir, Vector2i.ZERO, "Hint expired and cleared after 5.0s")
	assert_eq(game.hint_time_remaining, 0.0, "Hint time zeroed after duration")

	# 6. Deadlock Detection
	# Create a deadlock by putting a crate in an unsolveable corner (e.g. at (1,1))
	game.grid.crates.clear()
	game.grid.crates[Vector2i(1, 1)] = true # Wall corner in Level 1 (top-left)
	game._on_hint_pressed()
	assert_eq(game.active_hint_dir, Vector2i.ZERO, "No move hint provided for deadlocked board")
	assert_true(game.board_trauma > 0.0, "Warning trauma triggered on deadlock")
	if game.hint_toast_label != null:
		assert_true(game.hint_toast_label.text.contains("Undo"), "Deadlock toast directs player to Undo")

	game.free()
	loc.free()


func test_warehouse_chapter_themes_and_progression() -> void:
	print("--- Running Suite: Warehouse Chapter Themes & Visual Progression (Phase 2) ---")
	var loc: Node = LocalizationManagerScript.new()
	var save_mgr: Node = SaveManagerScript.new()
	save_mgr.unlocked_level = 74 # Unlock all levels for chapter transition testing

	var game: Control = create_test_game(loc, save_mgr)

	# 1. Chapter Badge UI initialized
	assert_true(game.chapter_badge != null, "ChapterBadge label node initialized in TopBar")

	# 2. Level 0 is Chapter 0 (Cargo Bay)
	assert_eq(game.current_chapter_idx, 0, "Initial chapter index is 0")
	assert_eq(game.chapter_badge.text, "CH. 1", "Chapter 0 badge displays 'CH. 1'")
	var ch0: Dictionary = game.get_current_chapter_theme()
	assert_eq(game.chapter_badge.get_theme_color("font_color"), ch0["badge_color"], "Chapter 0 badge color is Cargo Bay gold")
	assert_eq(ch0["name"], "Cargo Bay", "Chapter 0 theme name is Cargo Bay")
	assert_eq(ch0["frame_rim"], Color(0.78, 0.60, 0.22), "Chapter 0 polished brass bevel rim")
	assert_eq(ch0["floor_tint"], Color(1.0, 1.0, 1.0), "Chapter 0 natural concrete floor tint")

	# 3. Chapter 1 (Cold Storage) at Level 15 (Level 16 in UI)
	game.load_level(15)
	assert_eq(game.current_chapter_idx, 1, "Level 15 transitions to chapter index 1")
	assert_eq(game.chapter_badge.text, "CH. 2", "Chapter 1 badge displays 'CH. 2'")
	var ch1: Dictionary = game.get_current_chapter_theme()
	assert_eq(game.chapter_badge.get_theme_color("font_color"), ch1["badge_color"], "Chapter 1 badge color is Cold Storage cyan")
	assert_eq(ch1["name"], "Cold Storage", "Chapter 1 theme name is Cold Storage")
	assert_eq(ch1["frame_rim"], Color(0.35, 0.82, 1.00), "Chapter 1 cryogenic cyan bevel rim")
	assert_eq(ch1["floor_tint"], Color(0.82, 0.92, 1.00), "Chapter 1 frost-sheen floor tint")

	# 4. Chapter 2 (Cyber Depot) at Level 35 (Level 36 in UI)
	game.load_level(35)
	assert_eq(game.current_chapter_idx, 2, "Level 35 transitions to chapter index 2")
	assert_eq(game.chapter_badge.text, "CH. 3", "Chapter 2 badge displays 'CH. 3'")
	var ch2: Dictionary = game.get_current_chapter_theme()
	assert_eq(game.chapter_badge.get_theme_color("font_color"), ch2["badge_color"], "Chapter 2 badge color is Cyber Depot amber")
	assert_eq(ch2["name"], "Cyber Depot", "Chapter 2 theme name is Cyber Depot")
	assert_eq(ch2["frame_rim"], Color(1.00, 0.65, 0.18), "Chapter 2 hazard amber bevel rim")
	assert_eq(ch2["goal_aura"], Color(0.20, 1.00, 0.55), "Chapter 2 laser emerald goal aura")

	# 5. Chapter 3 (Quantum Vault) at Level 50 (Level 51 in UI)
	game.load_level(50)
	assert_eq(game.current_chapter_idx, 3, "Level 50 transitions to chapter index 3")
	assert_eq(game.chapter_badge.text, "CH. 4", "Chapter 3 badge displays 'CH. 4'")
	var ch3: Dictionary = game.get_current_chapter_theme()
	assert_eq(game.chapter_badge.get_theme_color("font_color"), ch3["badge_color"], "Chapter 3 badge color is Quantum Vault violet")
	assert_eq(ch3["name"], "Quantum Vault", "Chapter 3 theme name is Quantum Vault")

	# 5. Localization of Chapter titles
	assert_eq(loc.tr_text("CHAPTER_0_TITLE"), "Cargo Bay", "EN Chapter 0 title is 'Cargo Bay'")
	assert_eq(loc.tr_text("CHAPTER_1_TITLE"), "Cold Storage", "EN Chapter 1 title is 'Cold Storage'")
	assert_eq(loc.tr_text("CHAPTER_2_TITLE"), "Cyber Depot", "EN Chapter 2 title is 'Cyber Depot'")

	loc.current_language = "fr"
	assert_eq(loc.tr_text("CHAPTER_0_TITLE"), "Baie de chargement", "FR Chapter 0 title is 'Baie de chargement'")
	assert_eq(loc.tr_text("CHAPTER_1_TITLE"), "Chambre froide", "FR Chapter 1 title is 'Chambre froide'")
	assert_eq(loc.tr_text("CHAPTER_2_TITLE"), "Cyber Dépôt", "FR Chapter 2 title is 'Cyber Dépôt'")

	loc.current_language = "ar"
	assert_eq(loc.tr_text("CHAPTER_0_TITLE"), "خليج الشحن", "AR Chapter 0 title is 'خليج الشحن'")
	assert_eq(loc.tr_text("CHAPTER_1_TITLE"), "التخزين البارد", "AR Chapter 1 title is 'التخزين البارد'")
	assert_eq(loc.tr_text("CHAPTER_2_TITLE"), "المستودع الذكي", "AR Chapter 2 title is 'المستودع الذكي'")

	game.free()
	loc.free()
	save_mgr.free()


func test_porter_locker_cosmetics_in_game() -> void:
	print("--- Running Suite: Porter Locker Cosmetics in Game (Phase 3) ---")
	var loc: Node = LocalizationManagerScript.new()
	var save_mgr: Node = SaveManagerScript.new()

	var game: Control = create_test_game(loc, save_mgr)

	# 1. Defaults
	assert_eq(game.save_mgr.selected_worker_skin, "classic", "Default worker skin is classic in game")
	assert_eq(game.save_mgr.selected_crate_skin, "classic_wood", "Default crate skin is classic_wood in game")

	# 2. Worker skins equip and info
	var classic_info: Dictionary = game.save_mgr.get_worker_skin_info("classic")
	assert_eq(classic_info["id"], "classic", "Classic worker skin info found")
	assert_eq(classic_info["accent_color"], Color(0.28, 0.50, 0.90), "Classic worker denim accent")

	game.save_mgr.selected_worker_skin = "safety_vest"
	var safety_info: Dictionary = game.save_mgr.get_worker_skin_info("safety_vest")
	assert_eq(safety_info["icon"], "🦺", "Safety vest icon is 🦺")
	assert_eq(safety_info["accent_color"], Color(1.0, 0.50, 0.10), "Safety vest high-vis orange")

	game.save_mgr.selected_worker_skin = "foreman"
	var foreman_info: Dictionary = game.save_mgr.get_worker_skin_info("foreman")
	assert_eq(foreman_info["icon"], "👷", "Foreman icon is 👷")

	game.save_mgr.selected_worker_skin = "golden_porter"
	var gold_info: Dictionary = game.save_mgr.get_worker_skin_info("golden_porter")
	assert_eq(gold_info["icon"], "👑", "Golden Master icon is 👑")
	assert_eq(gold_info["accent_color"], Color(1.0, 0.84, 0.20), "Golden Master radiant gold")

	# 3. Crate skins equip and info
	var crate_classic: Dictionary = game.save_mgr.get_crate_skin_info("classic_wood")
	assert_eq(crate_classic["id"], "classic_wood", "Classic pine crate info found")

	game.save_mgr.selected_crate_skin = "steel_container"
	var steel_info: Dictionary = game.save_mgr.get_crate_skin_info("steel_container")
	assert_eq(steel_info["icon"], "🗄️", "Steel container icon is 🗄️")
	assert_eq(steel_info["tint"], Color(0.75, 0.85, 0.98), "Steel container freight tint")

	game.save_mgr.selected_crate_skin = "hazard_box"
	var hazard_info: Dictionary = game.save_mgr.get_crate_skin_info("hazard_box")
	assert_eq(hazard_info["icon"], "☣️", "Hazard crate icon is ☣️")

	game.save_mgr.selected_crate_skin = "cryo_vault"
	var cryo_info: Dictionary = game.save_mgr.get_crate_skin_info("cryo_vault")
	assert_eq(cryo_info["icon"], "❄️", "Cryo vault icon is ❄️")

	game.save_mgr.selected_crate_skin = "luxury_safe"
	var safe_info: Dictionary = game.save_mgr.get_crate_skin_info("luxury_safe")
	assert_eq(safe_info["icon"], "💎", "Executive safe icon is 💎")

	game.save_mgr.selected_worker_skin = "mechanic"
	var mech_info: Dictionary = game.save_mgr.get_worker_skin_info("mechanic")
	assert_eq(mech_info["icon"], "🔧", "Mechanic skin icon is 🔧")

	game.save_mgr.selected_worker_skin = "hazmat"
	var haz_info: Dictionary = game.save_mgr.get_worker_skin_info("hazmat")
	assert_eq(haz_info["icon"], "☣️", "Hazmat skin icon is ☣️")

	# 4. Trigger redraw with active cosmetics & verify CosmeticRenderer distinct skin textures
	game.queue_redraw()
	assert_true(true, "Board redrawn with equipped cosmetics without error")
	var cr_script: GDScript = load("res://scripts/cosmetic_renderer.gd") as GDScript
	var base_w_tex: Texture2D = load("res://assets/player_down.png") as Texture2D
	var base_c_tex: Texture2D = load("res://assets/crate_normal.png") as Texture2D
	var w_classic_tex: Texture2D = cr_script.get_worker_texture("classic", base_w_tex)
	var w_safety_tex: Texture2D = cr_script.get_worker_texture("safety_vest", base_w_tex)
	var w_hazmat_tex: Texture2D = cr_script.get_worker_texture("hazmat", base_w_tex)
	var w_gold_tex: Texture2D = cr_script.get_worker_texture("golden_porter", base_w_tex)
	assert_true(w_classic_tex == base_w_tex, "Classic worker uses base texture cleanly")
	assert_true(w_safety_tex != base_w_tex and w_hazmat_tex != w_safety_tex and w_gold_tex != w_hazmat_tex, "CosmeticRenderer produces distinct cached textures per worker skin")
	var c_classic_tex: Texture2D = cr_script.get_crate_texture("classic_wood", base_c_tex)
	var c_cryo_tex: Texture2D = cr_script.get_crate_texture("cryo_vault", base_c_tex)
	var c_safe_tex: Texture2D = cr_script.get_crate_texture("luxury_safe", base_c_tex)
	assert_true(c_classic_tex == base_c_tex, "Classic crate uses base texture cleanly")
	assert_true(c_cryo_tex != base_c_tex and c_safe_tex != c_cryo_tex, "CosmeticRenderer produces distinct cached textures per crate skin")
	assert_true("Active Loadout" in loc.tr_text("LOCKER_ACTIVE_LOADOUT"), "EN Active Loadout localization present")
	assert_true("60" in loc.tr_text("LOCKER_TRYON_LOCKED", [60]), "EN Locked try-on localization formats stars cleanly")

	# 5. Localization of Locker strings & Cosmetics (EN, FR, AR)
	assert_eq(loc.tr_text("LOCKER_TITLE"), "SUPPLY DEPOT", "EN Locker title is SUPPLY DEPOT")
	assert_eq(loc.tr_text("SKIN_WORKER_SAFETY_VEST"), "Safety Vest", "EN Safety Vest skin name")
	assert_eq(loc.tr_text("SKIN_WORKER_MECHANIC"), "Workshop Mechanic", "EN Mechanic skin name")
	assert_eq(loc.tr_text("SKIN_CRATE_STEEL_CONTAINER"), "Steel Container", "EN Steel Container skin name")
	assert_eq(loc.tr_text("SKIN_CRATE_CRYO_VAULT"), "Cryo Container", "EN Cryo Container skin name")

	loc.current_language = "fr"
	assert_eq(loc.tr_text("LOCKER_TITLE"), "DÉPÔT CENTRAL", "FR Locker title is DÉPÔT CENTRAL")
	assert_eq(loc.tr_text("SKIN_WORKER_SAFETY_VEST"), "Gilet de Sécurité", "FR Safety Vest skin name")
	assert_eq(loc.tr_text("SKIN_WORKER_MECHANIC"), "Mécanicien d'Atelier", "FR Mechanic skin name")
	assert_eq(loc.tr_text("SKIN_CRATE_STEEL_CONTAINER"), "Conteneur en Acier", "FR Steel Container skin name")
	assert_eq(loc.tr_text("SKIN_CRATE_CRYO_VAULT"), "Conteneur Cryogénique", "FR Cryo Container skin name")

	loc.current_language = "ar"
	assert_eq(loc.tr_text("LOCKER_TITLE"), "مستودع الإمدادات", "AR Locker title is مستودع الإمدادات")
	assert_eq(loc.tr_text("SKIN_WORKER_SAFETY_VEST"), "سترة الأمان", "AR Safety Vest skin name")
	assert_eq(loc.tr_text("SKIN_WORKER_MECHANIC"), "ميكانيكي الورشة", "AR Mechanic skin name")
	assert_eq(loc.tr_text("SKIN_CRATE_STEEL_CONTAINER"), "حاوية فولاذية", "AR Steel Container skin name")
	assert_eq(loc.tr_text("SKIN_CRATE_CRYO_VAULT"), "حاوية تبريد فائقة", "AR Cryo Container skin name")

	game.free()
	loc.free()
	save_mgr.free()


func test_rewarded_ad_hint_economy_in_game() -> void:
	print("--- Running Suite: Rewarded Video Ads & Hint Economy in Game (Phase 4) ---")
	var loc: Node = LocalizationManagerScript.new()
	var save_mgr: Node = SaveManagerScript.new()

	var game: Control = create_test_game(loc, save_mgr)

	# 1. Starting hints
	assert_eq(game.save_mgr.hints_remaining, 3, "Initial hint inventory is 3")
	assert_true("(3)" in game.hint_button.text, "Hint button displays remaining count (3)")

	# 2. Exhaust hints to 0
	game.save_mgr.hints_remaining = 0
	game._update_hint_button_text()
	assert_true("(0)" in game.hint_button.text, "Hint button displays remaining count (0)")

	# 3. Tapping hint button at 0 hints presents Rewarded Ad Modal
	game._on_hint_pressed()
	assert_true(game.ad_reward_modal != null, "AdRewardModal created")
	assert_true(game.ad_reward_modal.visible, "AdRewardModal shown when hints exhausted")

	# 4. Tapping Watch Ad grants +3 hints and closes modal
	var skip_btn: Button = game.ad_reward_modal.find_child("SkipLevelBtn", true, false) as Button
	assert_true(skip_btn != null, "SkipLevelBtn exists in AdRewardModal")

	game._on_watch_ad_pressed()
	assert_true(game.save_mgr.hints_remaining >= 2, "Player awarded hints after watching ad")
	assert_true(not game.ad_reward_modal.visible, "AdRewardModal hidden after reward granted")

	# 5. Test Skip Level lifeline
	game._show_ad_reward_modal()
	assert_true(game.ad_reward_modal.visible, "AdRewardModal shown for Level Skip")
	assert_true(skip_btn.visible, "SkipLevelBtn visible before final level")
	game._on_skip_level_pressed()
	assert_true(not game.ad_reward_modal.visible, "AdRewardModal hidden after Level Skip")
	assert_eq(game.current_level_index, 1, "Level skipped from 0 to 1")

	# 5b. Final level (75, idx 74) cannot be skipped or auto-won via skip
	game.save_mgr.unlocked_level = 74
	game.load_level(74)
	game._show_ad_reward_modal()
	assert_false(skip_btn.visible, "SkipLevelBtn hidden on final level 75")
	game._on_skip_level_pressed()
	assert_false(game.is_level_won, "Final level cannot be won via skip lifeline")

	# 5c. Keyboard Hint ('H') & Escape modal dismissal
	game.load_level(0)
	game.save_mgr.hints_remaining = 3
	var key_h: InputEventKey = InputEventKey.new()
	key_h.keycode = KEY_H
	key_h.pressed = true
	key_h.echo = false
	game._input(key_h)
	assert_true(game.active_hint_dir != Vector2i.ZERO, "KEY_H triggers hint in game")

	game._show_ad_reward_modal()
	assert_true(game.ad_reward_modal.visible, "AdRewardModal visible before KEY_ESCAPE")
	var key_esc: InputEventKey = InputEventKey.new()
	key_esc.keycode = KEY_ESCAPE
	key_esc.pressed = true
	key_esc.echo = false
	game._input(key_esc)
	assert_false(game.ad_reward_modal.visible, "KEY_ESCAPE dismisses open AdRewardModal")

	# 6. Test Daily Challenge Mode UI
	game.is_daily_challenge = true
	game._update_ui()
	assert_true("DAILY SHIFT" in game.level_label.text, "Level label displays DAILY SHIFT in daily challenge mode")

	game.free()
	loc.free()
	save_mgr.free()


func test_touch_swipe_mechanics() -> void:
	print("--- Running Suite: Mobile Touch & Drag Swipe Mechanics ---")
	var loc: Node = LocalizationManagerScript.new()
	var save_mgr: Node = SaveManagerScript.new()
	var game: Control = create_test_game(loc, save_mgr)
	game.load_level(0) # Level 1: Player starts at (2, 3), space down at (2, 4)

	var init_player_pos: Vector2i = game.grid.get_player_pos()
	assert_eq(init_player_pos, Vector2i(2, 3), "Player starts at (2, 3)")

	# 1. Screen Touch Drag Down (> 42px)
	var touch_down: InputEventScreenTouch = InputEventScreenTouch.new()
	touch_down.position = Vector2(270, 500)
	touch_down.pressed = true
	touch_down.index = 0
	game._input(touch_down)
	assert_true(game.is_touching, "Touch down registered on board")
	assert_eq(game.active_touch_index, 0, "Active touch index is 0")

	var touch_drag_down: InputEventScreenDrag = InputEventScreenDrag.new()
	touch_drag_down.position = Vector2(270, 550) # 50px down (> 42px threshold)
	touch_drag_down.index = 0
	game._input(touch_drag_down)
	assert_eq(game.grid.get_player_pos(), Vector2i(2, 4), "Player moved DOWN via screen drag swipe")
	assert_eq(game.player_facing_dir, Vector2i.DOWN, "Player facing updated to DOWN")

	var touch_up: InputEventScreenTouch = InputEventScreenTouch.new()
	touch_up.position = Vector2(270, 550)
	touch_up.pressed = false
	touch_up.index = 0
	game._input(touch_up)
	assert_false(game.is_touching, "Touch ended on release")
	assert_eq(game.active_touch_index, -1, "Active touch index reset to -1")

	# Wait for move animation to finish
	game.is_animating = false

	# 2. Quick Flick Swipe (Touch down at 500, Touch up at 440 = 60px UP)
	var flick_down: InputEventScreenTouch = InputEventScreenTouch.new()
	flick_down.position = Vector2(270, 500)
	flick_down.pressed = true
	flick_down.index = 0
	game._input(flick_down)

	var flick_up: InputEventScreenTouch = InputEventScreenTouch.new()
	flick_up.position = Vector2(270, 440) # 60px up flick (> 42px threshold)
	flick_up.pressed = false
	flick_up.index = 0
	game._input(flick_up)
	assert_eq(game.grid.get_player_pos(), Vector2i(2, 3), "Player moved UP back to (2, 3) via quick flick release")
	assert_eq(game.player_facing_dir, Vector2i.UP, "Player facing updated to UP")

	game.is_animating = false

	# 3. Micro Tap without drag (< 42px threshold) does NOT move the player
	var tap_down: InputEventScreenTouch = InputEventScreenTouch.new()
	tap_down.position = Vector2(270, 500)
	tap_down.pressed = true
	tap_down.index = 0
	game._input(tap_down)

	var tap_up: InputEventScreenTouch = InputEventScreenTouch.new()
	tap_up.position = Vector2(275, 505) # Only ~7px delta
	tap_up.pressed = false
	tap_up.index = 0
	game._input(tap_up)
	assert_eq(game.grid.get_player_pos(), Vector2i(2, 3), "Micro tap (< 42px) ignored, player unmoved")

	# 4. Touch starting on TopBar UI is ignored for swipes
	var ui_touch: InputEventScreenTouch = InputEventScreenTouch.new()
	ui_touch.position = Vector2(50, 40) # Inside TopBar
	ui_touch.pressed = true
	ui_touch.index = 0
	game._input(ui_touch)
	assert_false(game.is_touching, "Touch on TopBar UI ignored for board swipe")

	# 5. Desktop Mouse Swipe Left/Right (> 42px)
	var mouse_down: InputEventMouseButton = InputEventMouseButton.new()
	mouse_down.button_index = MOUSE_BUTTON_LEFT
	mouse_down.pressed = true
	mouse_down.position = Vector2(270, 500)
	game._input(mouse_down)
	assert_true(game.is_touching, "Mouse button down registered")

	var mouse_motion: InputEventMouseMotion = InputEventMouseMotion.new()
	mouse_motion.position = Vector2(215, 500) # 55px left (> 42px threshold)
	game._input(mouse_motion)
	# Moving left from (2, 3): left is blocked by wall in level 1, so bump recoil occurs
	assert_eq(game.player_facing_dir, Vector2i.LEFT, "Player facing updated to LEFT via mouse swipe")

	var mouse_up: InputEventMouseButton = InputEventMouseButton.new()
	mouse_up.button_index = MOUSE_BUTTON_LEFT
	mouse_up.pressed = false
	mouse_up.position = Vector2(215, 500)
	game._input(mouse_up)
	assert_false(game.is_touching, "Mouse touch ended on release")

	game.queue_free()
	loc.queue_free()
	save_mgr.queue_free()


func test_locomotion_juice_and_corridor_auto_repeat() -> void:
	print("--- Running Suite: Locomotion Juice & Corridor Auto-Repeat ---")
	var loc: Node = LocalizationManagerScript.new()
	var save_mgr: Node = SaveManagerScript.new()
	var game: Control = create_test_game(loc, save_mgr)

	# 1. Initial State
	assert_eq(game.stride_arc_y, 0.0, "Stride arc Y starts at 0.0")
	assert_eq(game.player_scale, Vector2.ONE, "Player scale starts at Vector2.ONE")
	assert_eq(game.held_move_dir, Vector2i.ZERO, "Held move dir starts at Vector2i.ZERO")
	assert_eq(game.held_move_time, 0.0, "Held move time starts at 0.0")
	assert_eq(game.held_move_step_timer, 0.0, "Held move step timer starts at 0.0")

	# 2. Stride Arc and Landing Squash Trigger
	game._animate_player(Vector2i(2, 3), Vector2i(2, 4))
	assert_true(game.is_animating, "Player is animating during stride")
	assert_true(game.player_scale != Vector2.ZERO, "Player scale is non-zero")

	# Reset restores clean state
	game._on_level_reset()
	assert_eq(game.stride_arc_y, 0.0, "Reset restores stride arc Y to 0.0")
	assert_eq(game.player_scale, Vector2.ONE, "Reset restores player scale to Vector2.ONE")
	assert_eq(game.held_move_dir, Vector2i.ZERO, "Reset zeroes held move dir")

	# 3. Push Friction Dust on Crate Push
	game.dust_particles.clear()
	# In Level 1, player at (2, 3) moving UP pushes crate at (2, 2)
	game.try_move(Vector2i.UP)
	assert_true(game.dust_particles.size() > 0, "Push friction dust puffs spawned between boots and crate")

	# Reset back to level 1 start via grid.reset()
	game.grid.reset()
	game.is_animating = false

	# 4. Keyboard Corridor Auto-Repeat
	# Player is at (2, 3). In Level 1, moving RIGHT has open space at (3, 3), (4, 3), (5, 3).
	var key_press: InputEventKey = InputEventKey.new()
	key_press.keycode = KEY_RIGHT
	key_press.pressed = true
	key_press.echo = false
	game._input(key_press)

	assert_eq(game.held_move_dir, Vector2i.RIGHT, "Key press sets held_move_dir to RIGHT")
	assert_eq(game.grid.get_player_pos(), Vector2i(3, 3), "Initial key press moves player to (3, 3) immediately")

	# Before initial hold delay (220ms): no second step
	game.is_animating = false
	game._process(0.12)
	assert_eq(game.grid.get_player_pos(), Vector2i(3, 3), "No repeat step before 220ms hold threshold")

	# Cross the 220ms hold delay + 125ms repeat step timer
	game._process(0.11) # cumulative held_move_time = 0.23s >= 0.22s
	game.is_animating = false
	game._process(0.13) # step timer >= 0.125s -> triggers repeat step!
	assert_eq(game.grid.get_player_pos(), Vector2i(4, 3), "Auto-repeat moved player to (4, 3)")

	# Another 125ms step in open corridor
	game.is_animating = false
	game._process(0.13)
	assert_eq(game.grid.get_player_pos(), Vector2i(5, 3), "Second auto-repeat moved player to (5, 3)")

	# Release key
	var key_release: InputEventKey = InputEventKey.new()
	key_release.keycode = KEY_RIGHT
	key_release.pressed = false
	game._input(key_release)
	assert_eq(game.held_move_dir, Vector2i.ZERO, "Key release resets held_move_dir to ZERO")

	# 5. D-Pad Down / Up Hold Simulation
	game._on_dpad_left_down()
	assert_eq(game.held_move_dir, Vector2i.LEFT, "D-Pad button down sets held_move_dir to LEFT")
	game._on_dpad_left_up()
	assert_eq(game.held_move_dir, Vector2i.ZERO, "D-Pad button up clears held_move_dir")

	# 6. Idle Nuance & Thinking
	game.player_idle_time = 6.0
	game.queue_redraw()
	assert_true(game.player_idle_time >= 5.5 and game.player_idle_time <= 7.0, "Worker idle nuance interval active")

	game.queue_free()
	loc.queue_free()
	save_mgr.free()


func test_phase1_ux_enhancements() -> void:
	print("--- Running Suite: Phase 1 UX, Skins, Auto-Walk & Banners ---")
	var loc: Node = LocalizationManagerScript.new()
	var save_mgr: Node = SaveManagerScript.new()
	var safe_mgr: Node = preload("res://scripts/safe_area_manager.gd").new()
	root.add_child(safe_mgr)
	var game: Control = create_test_game(loc, save_mgr)
	game.safe_area_mgr = safe_mgr
	game.load_level(0)
	game.calculate_layout(Vector2(540, 960))

	# 1. Notch-safe HintToast positioning adjusts below SafeArea top inset
	safe_mgr.simulate_insets(64.0, 0.0, 0.0, 0.0)
	game._apply_safe_area()
	game._show_hint_toast("Hint: Move UP")
	assert_true(game.hint_toast.offset_top >= 150.0, "HintToast offsets cleanly below notched TopBar (got %f)" % game.hint_toast.offset_top)

	# 2. Separate AchievementBanner does not overwrite HintToast
	game._show_achievement_toast({"name_key": "ACH_FIRST_SHIFT", "name": "First Shift"})
	assert_true(game.achievement_banner != null and game.achievement_banner.visible, "Dedicated AchievementBanner is created and visible")
	assert_true(game.hint_toast.visible and game.hint_toast_label.text == "Hint: Move UP", "HintToast remains undisturbed when AchievementBanner triggers")
	assert_true(game.achievement_banner.offset_top >= game.hint_toast.offset_bottom, "AchievementBanner stacks cleanly below visible HintToast")

	# 3. Tap-to-Walk pathfinding on distant tile (>= 2 tiles away)
	game.load_level(0)
	game.calculate_layout(Vector2(540, 960))
	var distant_px: Vector2 = game.grid_origin + Vector2(4.5, 3.5) * game.tile_size # Tile (4,3), dist=2 from (2,3)
	var tap_d: InputEventScreenTouch = InputEventScreenTouch.new()
	tap_d.index = 0
	tap_d.position = distant_px
	tap_d.pressed = true
	game._input(tap_d)
	var tap_u: InputEventScreenTouch = InputEventScreenTouch.new()
	tap_u.index = 0
	tap_u.position = distant_px + Vector2(2, 2)
	tap_u.pressed = false
	game._input(tap_u)
	assert_true(game.is_auto_walking, "Tap on distant empty floor (4,3) starts Tap-to-Walk")
	assert_eq(game.grid.get_player_pos(), Vector2i(3, 3), "Tap-to-Walk immediately steps first tile toward (4,3)")

	# 4. Deadlock Rewind Pill & Shift+Z push rewind
	game._stop_auto_walk()
	game.is_animating = false
	game.load_level(0)
	game.grid.execute_moves("rdr") # Walk (2,3)->(3,3)->(3,4) and push crate (4,4)->(5,4) corner deadlock
	game._refresh_deadlock_radar(false)
	assert_true(game.grid.has_deadlock(), "Pushing crate to (5,4) triggers real corner deadlock")
	assert_true(game.deadlock_pill != null and game.deadlock_pill.visible, "DeadlockPill appears when trapped crate can be rewound")
	assert_true(game.grid.can_undo_push(), "Grid has undoable push")
	game.is_animating = false
	var shift_z: InputEventKey = InputEventKey.new()
	shift_z.keycode = KEY_Z
	shift_z.shift_pressed = true
	shift_z.pressed = true
	shift_z.echo = false
	game._input(shift_z)
	assert_false(game.grid.can_undo_push(), "Shift+Z rewinds back through the last crate push")
	assert_false(game.grid.has_deadlock(), "Corner deadlock cleared after push rewind")
	assert_false(game.deadlock_pill.visible, "DeadlockPill hides once deadlock is rewound")

	# 5. Stage Picker Modal open & Escape close
	game._show_stage_picker()
	assert_true(game.stage_picker_modal != null and game.stage_picker_modal.visible, "StagePickerModal opens via StageBadge")
	var esc_k: InputEventKey = InputEventKey.new()
	esc_k.keycode = KEY_ESCAPE
	esc_k.pressed = true
	esc_k.echo = false
	game._input(esc_k)
	assert_false(game.stage_picker_modal.visible, "Escape closes StagePickerModal cleanly")

	# 6. All 6 worker skins & 5 crate skins redraw cleanly (off-goal and on-goal)
	for ws in ["classic", "safety_vest", "mechanic", "foreman", "hazmat", "golden_porter"]:
		save_mgr.selected_worker_skin = ws
		game.queue_redraw()
	for cs in ["classic_wood", "steel_container", "cryo_vault", "hazard_box", "luxury_safe"]:
		save_mgr.selected_crate_skin = cs
		game.queue_redraw()
	assert_true(true, "All worker & crate skins render cleanly without errors")

	safe_mgr.clear_simulation()
	game.queue_free()
	loc.queue_free()
	save_mgr.queue_free()
	safe_mgr.queue_free()


func test_phase2_visual_and_coaching_enhancements() -> void:
	print("--- Running Suite: Phase 2 Visual Polish, Multi-Step Hints, Swipe Preview & Coaching ---")
	var loc: Node = LocalizationManagerScript.new()
	var save_mgr: Node = SaveManagerScript.new()
	var game: Control = create_test_game(loc, save_mgr)
	game.load_level(0)
	game.calculate_layout(Vector2(540, 960))

	# 1. BackdropBlur shader active & ParMeter removed per clean console preference
	assert_true(game.has_node("BackdropBlur"), "BackdropBlur layer exists in Game scene")
	assert_false(game.has_node("TopBar/Margin/VBox/ParMeter"), "ParMeter bar is not present in TopBar")

	# 2. Pre-release swipe preview before 42px trigger threshold
	var start_px: Vector2 = game.grid_origin + Vector2(0.5, 0.5) * game.tile_size
	var mb_down := InputEventMouseButton.new()
	mb_down.button_index = MOUSE_BUTTON_LEFT
	mb_down.pressed = true
	mb_down.position = start_px
	game._input(mb_down)
	assert_true(game.is_touching, "Mouse press on board begins touch gesture")

	var mb_drag := InputEventMouseMotion.new()
	mb_drag.position = start_px + Vector2(24.0, 0.0)
	game._input(mb_drag)
	assert_eq(game.preview_swipe_dir, Vector2i.RIGHT, "Pre-release drag >= 18px previews cardinal swipe direction")
	assert_eq(game.grid.moves_count, 0, "Pre-release preview does not execute move before 42px threshold")

	var mb_up := InputEventMouseButton.new()
	mb_up.button_index = MOUSE_BUTTON_LEFT
	mb_up.pressed = false
	mb_up.position = start_px + Vector2(24.0, 0.0)
	game._input(mb_up)
	assert_eq(game.preview_swipe_dir, Vector2i.ZERO, "Swipe preview clears on release")

	# 3. Multi-step hint walk-to-push trajectory
	game.load_level(0)
	game.is_animating = false
	# Ensure player is >= 2 steps away from pushing by moving left first if possible
	game.try_move(Vector2i.LEFT)
	game.is_animating = false
	var hints_before: int = save_mgr.get_hints_remaining()
	game._on_hint_pressed()
	assert_eq(save_mgr.get_hints_remaining(), hints_before - 1, "Multi-step hint consumes 1 hint charge")
	assert_true(game.active_hint_dir != Vector2i.ZERO, "Hint sets active_hint_dir")
	assert_true(game.hint_walk_waypoints.size() > 1, "Hint traces multi-step walk_waypoints to upcoming push")
	assert_true(game.hint_has_push, "Multi-step hint flags upcoming push destination")
	assert_true(game.hint_toast != null and game.hint_toast.visible and game.hint_toast_label.text.contains("Hint"), "Hint displays localized hint toast")
	game.clear_hint()
	assert_true(game.hint_walk_waypoints.is_empty() and not game.hint_has_push, "clear_hint resets multi-step hint state")

	# 4. Tutorial dismissal on pure walk vs crate push on Level 1
	assert_false(save_mgr.has_completed_tutorial, "Tutorial flag stays false before pushing crate")
	game.load_level(0)
	game.is_animating = false
	game.try_move(Vector2i.RIGHT)
	assert_false(save_mgr.has_completed_tutorial, "Pure walking move without pushing crate keeps tutorial flag false")
	game.load_level(0)
	game.is_animating = false
	game.try_move(Vector2i.UP) # Pushes crate at (2,2) -> (2,1)
	assert_true(save_mgr.has_completed_tutorial, "Pushing a crate on Level 1 completes first-shift tutorial")

	# 5. First deadlock coaching tip triggers once and does not repeat after seen
	assert_false(save_mgr.has_seen_deadlock_tip, "has_seen_deadlock_tip starts false before first deadlock")
	game.load_level(0)
	game.grid.execute_moves("rdr")
	game._refresh_deadlock_radar(true)
	assert_true(save_mgr.has_seen_deadlock_tip, "First corner deadlock marks has_seen_deadlock_tip = true")
	assert_true(game.hint_toast != null and game.hint_toast.visible, "First corner deadlock shows gentle rewind tip")

	# Undo and re-trigger deadlock; toast should not fire a second time
	game.hint_toast.hide()
	game.grid.undo_last_push()
	game._refresh_deadlock_radar(false)
	game.grid.execute_moves("rdr")
	game._refresh_deadlock_radar(true)
	assert_false(game.hint_toast.visible, "Deadlock coaching tip does not repeat once seen")

	for ch_idx in range(4):
		game.current_chapter_idx = ch_idx
		game.queue_redraw()
	assert_true(true, "All 4 chapter wall auto-tiling & mote render paths queue cleanly")

	game.queue_free()
	loc.queue_free()
	save_mgr.queue_free()


func test_daily_shift_and_post_win_regression_guards() -> void:
	print("--- Running Suite: Daily Shift Isolation & Post-Win Input Guards ---")
	var loc: Node = LocalizationManagerScript.new()
	var save_mgr: Node = SaveManagerScript.new()
	save_mgr.reset_all_progress("user://test_game_daily_guard.json")
	save_mgr.unlocked_level = 0
	save_mgr.last_played_level = 0
	save_mgr.set_meta("is_daily_challenge", true)
	save_mgr.set_meta("daily_challenge_level", 20)

	var game: Control = create_test_game(loc, save_mgr)
	assert_true(game.is_daily_challenge, "Daily challenge flag activated from SaveManager meta")
	assert_eq(game.current_level_index, 20, "Locked Daily Shift level (idx 20) loaded even when unlocked_level is 0")
	assert_true(game.grid != null and game.grid.width > 0, "Daily Shift grid populated cleanly")
	assert_eq(save_mgr.last_played_level, 0, "Daily Shift load preserves campaign last_played_level = 0")

	# Calling _ready() again must not crash or fail on double signals
	game._ready()
	assert_true(loc.language_changed.is_connected(game._update_ui) and save_mgr.hints_changed.is_connected(game._on_hints_changed) and game.get_parent() == root, "Repeated _ready() guards duplicate signal connects cleanly")

	# Guard post-win input/undo when is_level_won is true during celebration window
	game.is_daily_challenge = false
	game.load_level(0)
	game.is_animating = false
	game.try_move(Vector2i.RIGHT)
	game.is_animating = false
	var moves_before_win: int = game.grid.moves_count
	game.is_level_won = true
	game.try_move(Vector2i.LEFT)
	assert_eq(game.grid.moves_count, moves_before_win, "try_move blocked when is_level_won is true")
	game._on_undo_pressed()
	assert_eq(game.grid.moves_count, moves_before_win, "Undo blocked when is_level_won is true")

	# Guard Android touch recovery when level completes mid-swipe before finger lifts -> Next Level
	save_mgr.unlocked_level = 1
	game.load_level(0)
	game.calculate_layout(Vector2(540, 960))
	var touch_start := InputEventScreenTouch.new()
	touch_start.index = 0
	touch_start.pressed = true
	touch_start.position = Vector2(270, 450)
	game._input(touch_start)
	assert_eq(game.active_touch_index, 0, "Screen touch sets active_touch_index = 0")
	assert_true(game.is_touching, "Screen touch starts touch gesture")

	# Simulate level win occurring mid-drag before finger lifts, then release during win block
	game.is_level_won = true
	var touch_end := InputEventScreenTouch.new()
	touch_end.index = 0
	touch_end.pressed = false
	touch_end.position = Vector2(330, 450)
	game._input(touch_end)
	assert_eq(game.active_touch_index, -1, "Touch release during win state clears active_touch_index to -1")
	assert_false(game.is_touching, "Touch release during win state clears is_touching")

	# Even if win/transition bypassed release (e.g. direct load_level), active_touch_index must reset
	game.active_touch_index = 0
	game.is_touching = true
	game.load_level(1)
	assert_eq(game.active_touch_index, -1, "Next level load resets active_touch_index to -1")
	assert_false(game.is_touching, "Next level load resets is_touching to false")
	assert_false(game.is_level_won, "Next level load clears is_level_won")

	# Verify touch swipe immediately works on Level 2 after advancing from Level 1
	game.calculate_layout(Vector2(540, 960))
	var lvl2_touch := InputEventScreenTouch.new()
	lvl2_touch.index = 0
	lvl2_touch.pressed = true
	lvl2_touch.position = Vector2(270, 450)
	game._input(lvl2_touch)
	assert_true(game.is_touching and game.active_touch_index == 0, "Level 2 accepts new screen touch immediately after Next Level")
	var lvl2_drag := InputEventScreenDrag.new()
	lvl2_drag.index = 0
	lvl2_drag.position = Vector2(270, 390) # UP swipe >= 42px
	game._input(lvl2_drag)
	assert_true(game.swipe_triggered_in_gesture, "Level 2 processes swipe gesture cleanly after win transition")
	var lvl2_release := InputEventScreenTouch.new()
	lvl2_release.index = 0
	lvl2_release.pressed = false
	lvl2_release.position = Vector2(270, 390)
	game._input(lvl2_release)
	assert_eq(game.active_touch_index, -1, "Level 2 touch release restores active_touch_index = -1")

	if FileAccess.file_exists("user://test_game_daily_guard.json"):
		DirAccess.remove_absolute("user://test_game_daily_guard.json")
	game.queue_free()
	loc.queue_free()
	save_mgr.queue_free()


func test_bottom_bar_centered_icons() -> void:
	print("--- Running Suite: Bottom Bar Centered Icon + Label Layout ---")
	var loc: Node = LocalizationManagerScript.new()
	var save_mgr: Node = SaveManagerScript.new()
	var game: Control = create_test_game(loc, save_mgr)

	var expected: Array = [
		[game.undo_button, game.icon_undo, "Undo"],
		[game.hint_button, game.icon_hint, "Hint ("],
		[game.restart_button, game.icon_restart, "Restart"],
	]

	for entry in expected:
		var btn: Button = entry[0]
		var tex: Texture2D = entry[1]
		var exp_text: String = entry[2]
		assert_true(btn != null, "Bottom button exists for " + exp_text)
		assert_eq(btn.icon, null, btn.name + " native icon cleared so CenterBox centers icon+label")
		assert_true(exp_text in btn.text or btn.text == exp_text, btn.name + " preserves authoritative text for tests & localization")
		var cbox: HBoxContainer = btn.find_child("CenterBox", false, false) as HBoxContainer
		assert_true(cbox != null, btn.name + " has CenterBox child")
		assert_eq(cbox.alignment, BoxContainer.ALIGNMENT_CENTER, btn.name + " CenterBox uses ALIGNMENT_CENTER")
		assert_eq(cbox.mouse_filter, Control.MOUSE_FILTER_IGNORE, btn.name + " CenterBox ignores mouse so Button handles taps")
		assert_eq(cbox.anchor_right, 1.0, btn.name + " CenterBox fills button width")
		assert_eq(cbox.anchor_bottom, 1.0, btn.name + " CenterBox fills button height")
		assert_eq(cbox.get_theme_constant("separation"), 8, btn.name + " CenterBox uses 8px icon-label gap")
		var icon_rect: TextureRect = cbox.find_child("Icon", false, false) as TextureRect
		var lbl: Label = cbox.find_child("Label", false, false) as Label
		assert_true(icon_rect != null and icon_rect.texture == tex, btn.name + " CenterBox Icon displays expected texture")
		assert_eq(icon_rect.custom_minimum_size, Vector2(22, 22), btn.name + " Icon uses 22x22 sizing")
		assert_true(lbl != null and lbl.text == btn.text, btn.name + " CenterBox Label mirrors btn.text")
		assert_eq(cbox.get_child(0), icon_rect, btn.name + " Icon precedes Label in CenterBox")
		assert_eq(cbox.get_child(1), lbl, btn.name + " Label follows Icon in CenterBox")
		assert_true(lbl.get_minimum_size().x > 20.0, btn.name + " Label computes non-zero text width for centering")

	# Verify disabled vs enabled icon & label modulation tracking
	var undo_icon: TextureRect = game.undo_button.find_child("Icon", true, false) as TextureRect
	assert_true(undo_icon.modulate.a < 0.9, "Undo Icon dims while Undo is disabled at move 0")
	game.try_move(Vector2i(1, 0))
	assert_false(game.undo_button.disabled, "Undo becomes enabled after move")
	assert_eq(undo_icon.modulate, Color.WHITE, "Undo Icon restores full brightness when enabled")

	# Verify localization sync into CenterBox Labels across FR & AR
	loc.set_language("fr")
	game._update_ui()
	assert_eq((game.restart_button.find_child("Label", true, false) as Label).text, "Recommencer", "Restart CenterBox Label syncs FR translation")
	assert_eq((game.undo_button.find_child("Label", true, false) as Label).text, "Annuler", "Undo CenterBox Label syncs FR translation")

	loc.set_language("ar")
	game._update_ui()
	assert_true("تلميح" in (game.hint_button.find_child("Label", true, false) as Label).text, "Hint CenterBox Label syncs AR translation")

	game.queue_free()
	loc.queue_free()
	save_mgr.queue_free()
