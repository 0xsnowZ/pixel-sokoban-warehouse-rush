extends SceneTree

## Headless test script for SaveManager (Pixel Porter PRD v1.md Sections 2, 6, & 11).
## Run via: godot --headless --path . -s tests/test_save_manager.gd

const SaveManagerScript = preload("res://scripts/save_manager.gd")
const TEST_SAVE_PATH: String = "user://test_save_manager_data.json"

var _passed_suites: int = 0
var _failed_suites: int = 0
var _total_assertions: int = 0
var _failed_assertions: int = 0


func _init() -> void:
	print("==================================================")
	print("   Pixel Porter - SaveManager Headless Tests     ")
	print("==================================================")

	_cleanup_test_file()

	run_suite("Default State & Unlock Rules", test_defaults_and_unlocks)
	run_suite("Score Recording & Best Move Tracking", test_score_recording)
	run_suite("3-Star Rating Calculations & Tracking", test_star_rating_system)
	run_suite("Warehouse Chapters Progression (Phase 2)", test_warehouse_chapters_progression)
	run_suite("Porter Locker Cosmetics & Star Economy (Phase 3)", test_porter_locker_cosmetics)
	run_suite("Persistence (Save & Load to Disk)", test_persistence)
	run_suite("Corrupt & Missing File Resilience", test_corrupt_and_missing_file)
	run_suite("Breakout Hit Engine: Star Vaults, Daily Challenge & Level Skip", test_breakout_hit_engine)
	run_suite("Phase 2 Onboarding & Deadlock Coaching Flags", test_phase2_coaching_flags)
	run_suite("Regression Guards: Multi-Day Streak, Bounds & Undo Push", test_regression_guards)
	run_suite("L75-DNA Campaign Difficulty Escalation", test_campaign_difficulty_escalation)

	_cleanup_test_file()

	print("\n==================================================")
	print("Test Suites: %d passed, %d failed" % [_passed_suites, _failed_suites])
	print("Assertions : %d total, %d failed" % [_total_assertions, _failed_assertions])
	print("==================================================")

	if _failed_assertions > 0 or _failed_suites > 0:
		printerr("FAILED: Test suite had failures.")
		quit(1)
	else:
		print("SUCCESS: All SaveManager tests passed successfully!")
		quit(0)


func _cleanup_test_file() -> void:
	if FileAccess.file_exists(TEST_SAVE_PATH):
		DirAccess.remove_absolute(TEST_SAVE_PATH)


func run_suite(suite_name: String, test_callable: Callable) -> void:
	print("\n--- Running Suite: %s ---" % suite_name)
	var prev_failures: int = _failed_assertions
	test_callable.call()
	if _failed_assertions == prev_failures:
		_passed_suites += 1
	else:
		_failed_suites += 1


func assert_true(condition: bool, message: String) -> void:
	_total_assertions += 1
	if condition:
		print("  [PASS] %s" % message)
	else:
		_failed_assertions += 1
		printerr("  [FAIL] Assertion failed: %s" % message)


func assert_false(condition: bool, message: String) -> void:
	assert_true(not condition, message)


func assert_equal(actual: Variant, expected: Variant, message: String) -> void:
	_total_assertions += 1
	if actual == expected:
		print("  [PASS] %s (got %s)" % [message, str(actual)])
	else:
		_failed_assertions += 1
		printerr("  [FAIL] %s - Expected: %s, Got: %s" % [message, str(expected), str(actual)])


func test_defaults_and_unlocks() -> void:
	var mgr = SaveManagerScript.new()
	assert_equal(mgr.unlocked_level, 0, "Initial unlocked level is 0 (first level)")
	assert_true(mgr.is_level_unlocked(0), "Level 0 is unlocked by default")
	assert_false(mgr.is_level_unlocked(1), "Level 1 is locked by default")
	assert_false(mgr.is_level_unlocked(5), "Level 5 is locked by default")
	assert_true(mgr.sound_enabled, "Sound is enabled by default")
	assert_true(mgr.music_enabled, "Music is enabled by default")
	assert_true(mgr.haptics_enabled, "Haptics is enabled by default")
	assert_equal(mgr.language, "en", "Default language is 'en'")

	# Signal tracking
	var unlocked_signals: Array[int] = []
	mgr.level_unlocked.connect(func(lvl: int): unlocked_signals.append(lvl))

	# Unlocking
	var ok: bool = mgr.unlock_level(1)
	assert_true(ok, "Unlocking level 1 returns true")
	assert_equal(mgr.unlocked_level, 1, "Unlocked level updated to 1")
	assert_true(mgr.is_level_unlocked(1), "Level 1 is now unlocked")
	assert_equal(unlocked_signals.size(), 1, "level_unlocked signal fired once")
	assert_equal(unlocked_signals[0], 1, "level_unlocked emitted with index 1")

	# Downgrade attempt
	var downgraded: bool = mgr.unlock_level(0)
	assert_false(downgraded, "Attempting to unlock an already lower level returns false")
	assert_equal(mgr.unlocked_level, 1, "Unlocked level remains 1")
	mgr.free()


func test_score_recording() -> void:
	var mgr = SaveManagerScript.new()
	assert_false(mgr.is_level_completed(0), "Level 0 not completed initially")

	# Record first completion: 15 moves, 8 pushes
	mgr.record_level_completion(0, 15, 8, TEST_SAVE_PATH)
	assert_true(mgr.is_level_completed(0), "Level 0 is now marked completed")
	assert_true(mgr.is_level_unlocked(1), "Level 1 unlocked after beating level 0")

	var rec: Dictionary = mgr.get_level_record(0)
	assert_equal(rec.get("best_moves"), 15, "Best moves is 15")
	assert_equal(rec.get("best_pushes"), 8, "Best pushes is 8")

	# Better run: 10 moves, 6 pushes
	mgr.record_level_completion(0, 10, 6, TEST_SAVE_PATH)
	rec = mgr.get_level_record(0)
	assert_equal(rec.get("best_moves"), 10, "Best moves improved to 10")
	assert_equal(rec.get("best_pushes"), 6, "Best pushes improved to 6")
	assert_equal(rec.get("last_moves"), 10, "Last moves is 10")

	# Worse run: 18 moves, 9 pushes
	mgr.record_level_completion(0, 18, 9, TEST_SAVE_PATH)
	rec = mgr.get_level_record(0)
	assert_equal(rec.get("best_moves"), 10, "Best moves preserved at 10")
	assert_equal(rec.get("best_pushes"), 6, "Best pushes preserved at 6")
	assert_equal(rec.get("last_moves"), 18, "Last moves updated to 18")
	mgr.free()


func test_star_rating_system() -> void:
	var mgr = SaveManagerScript.new()

	assert_equal(mgr.get_optimal_moves(0), 9, "Level 0 optimal moves is 9")
	assert_equal(mgr.calculate_stars(0, 20), 1, "20 moves earns 1 star on Level 0")
	assert_equal(mgr.calculate_stars(0, 14), 2, "14 moves earns 2 stars on Level 0")
	assert_equal(mgr.calculate_stars(0, 10), 3, "10 moves earns 3 stars on Level 0")

	mgr.record_level_completion(0, 20, 8, TEST_SAVE_PATH)
	assert_equal(mgr.get_level_stars(0), 1, "Level 0 stars is 1")
	assert_equal(mgr.get_total_stars(), 1, "Total stars is 1")
	assert_true(not mgr.is_level_crowned(0), "Level 0 not crowned with 20 moves")

	mgr.record_level_completion(0, 9, 4, TEST_SAVE_PATH)
	assert_equal(mgr.get_level_stars(0), 3, "Level 0 stars improved to 3")
	assert_equal(mgr.get_total_stars(), 3, "Total stars is 3")
	assert_true(mgr.is_level_crowned(0), "Level 0 crowned with optimal 9 moves")
	assert_equal(mgr.get_total_crowns(), 1, "Total crowns is 1")
	assert_equal(mgr.get_chapter_crowns(0), 1, "Chapter 0 crowns is 1")

	# Test chapter adaptive par tightening
	# Level 75 (idx 74, Quantum Vault): optimal = 170
	var opt_74: int = mgr.get_optimal_moves(74)
	assert_equal(opt_74, 170, "Level 75 optimal moves is 170")
	var targets_74: Dictionary = mgr.get_star_targets(74)
	# 3% of 170 = 5.1 -> ceili = 6 -> three_star is 176
	assert_equal(targets_74["three_star"], 176, "Level 75 has razor-sharp 3-star par of 176 (got %d)" % targets_74["three_star"])
	assert_equal(mgr.calculate_stars(74, 176), 3, "176 moves earns 3 stars on Level 75")
	assert_equal(mgr.calculate_stars(74, 177), 2, "177 moves drops to 2 stars on Level 75")
	mgr.free()


func test_persistence() -> void:
	var mgr1 = SaveManagerScript.new()
	mgr1.sound_enabled = false
	mgr1.haptics_enabled = false
	mgr1.language = "fr"
	mgr1.music_volume = 0.42
	mgr1.sfx_volume = 0.65
	mgr1.selected_bgm_track = 1
	mgr1.control_scheme = 2
	mgr1.record_level_completion(0, 8, 4, TEST_SAVE_PATH)
	mgr1.record_level_completion(1, 14, 7, TEST_SAVE_PATH)
	mgr1.last_played_level = 1
	var saved: bool = mgr1.save_data(TEST_SAVE_PATH)
	assert_true(saved, "Data saved successfully to disk")
	assert_true(FileAccess.file_exists(TEST_SAVE_PATH), "Save file exists on filesystem")

	# Load with brand new instance
	var mgr2 = SaveManagerScript.new()
	var loaded: bool = mgr2.load_data(TEST_SAVE_PATH)
	assert_true(loaded, "Data loaded successfully from disk")
	assert_equal(mgr2.unlocked_level, 2, "Loaded unlocked level is 2")
	assert_equal(mgr2.last_played_level, 1, "Loaded last played level is 1")
	assert_false(mgr2.sound_enabled, "Sound setting (false) persisted correctly")
	assert_false(mgr2.haptics_enabled, "Haptics setting (false) persisted correctly")
	assert_equal(mgr2.language, "fr", "Language ('fr') persisted correctly")
	assert_equal(mgr2.music_volume, 0.42, "Music volume (0.42) persisted correctly")
	assert_equal(mgr2.sfx_volume, 0.65, "SFX volume (0.65) persisted correctly")
	assert_equal(mgr2.selected_bgm_track, 1, "Selected BGM track (1) persisted correctly")
	assert_equal(mgr2.control_scheme, 2, "Control scheme (2 = Dual) persisted correctly")
	assert_equal(mgr2.get_control_scheme_name(), "DUAL", "Control scheme name is DUAL")
	mgr2.cycle_control_scheme()
	assert_equal(mgr2.control_scheme, 0, "Cycled control scheme to 0 = SWIPE")
	assert_true(mgr2.is_level_completed(0), "Level 0 completion persisted")
	assert_true(mgr2.is_level_completed(1), "Level 1 completion persisted")

	var rec0: Dictionary = mgr2.get_level_record(0)
	assert_equal(rec0.get("best_moves"), 8, "Persisted best moves for Level 0 is 8")
	assert_equal(rec0.get("best_pushes"), 4, "Persisted best pushes for Level 0 is 4")

	var rec1: Dictionary = mgr2.get_level_record(1)
	assert_equal(rec1.get("best_moves"), 14, "Persisted best moves for Level 1 is 14")
	assert_equal(rec1.get("best_pushes"), 7, "Persisted best pushes for Level 1 is 7")

	# Test reset_all_progress
	mgr2.reset_all_progress(TEST_SAVE_PATH)
	assert_equal(mgr2.unlocked_level, 0, "Unlocked level reset to 0")
	assert_true(mgr2.sound_enabled, "Sound reset to true")
	assert_true(mgr2.haptics_enabled, "Haptics reset to true")
	assert_equal(mgr2.language, "en", "Language reset to 'en'")
	assert_equal(mgr2.music_volume, 0.7, "Music volume reset to 0.7")
	assert_equal(mgr2.sfx_volume, 0.8, "SFX volume reset to 0.8")
	assert_equal(mgr2.selected_bgm_track, 0, "Selected BGM track reset to 0")
	assert_equal(mgr2.control_scheme, 0, "Control scheme reset to 0")
	assert_false(mgr2.is_level_completed(0), "Completed levels cleared on reset")

	mgr1.free()
	mgr2.free()


func test_corrupt_and_missing_file() -> void:
	var mgr = SaveManagerScript.new()
	var missing_ok: bool = mgr.load_data("user://non_existent_file_abc123.json")
	assert_false(missing_ok, "Loading missing file returns false without error")

	# Write corrupt text to file
	var bad_path: String = "user://corrupt_test_data.json"
	var f = FileAccess.open(bad_path, FileAccess.WRITE)
	f.store_string("{ this is not valid json : [ }")
	f.close()

	var corrupt_ok: bool = mgr.load_data(bad_path)
	assert_false(corrupt_ok, "Loading corrupt JSON returns false gracefully")
	DirAccess.remove_absolute(bad_path)
	mgr.free()


func test_warehouse_chapters_progression() -> void:
	var mgr = SaveManagerScript.new()

	# 1. Level to Chapter index mappings
	assert_equal(mgr.get_chapter_index(0), 0, "Level 0 maps to Chapter 0 (Cargo Bay)")
	assert_equal(mgr.get_chapter_index(14), 0, "Level 14 maps to Chapter 0 (Cargo Bay)")
	assert_equal(mgr.get_chapter_index(15), 1, "Level 15 maps to Chapter 1 (Cold Storage)")
	assert_equal(mgr.get_chapter_index(34), 1, "Level 34 maps to Chapter 1 (Cold Storage)")
	assert_equal(mgr.get_chapter_index(35), 2, "Level 35 maps to Chapter 2 (Cyber Depot)")
	assert_equal(mgr.get_chapter_index(49), 2, "Level 49 maps to Chapter 2 (Cyber Depot)")
	assert_equal(mgr.get_chapter_index(50), 3, "Level 50 maps to Chapter 3 (Quantum Vault)")
	assert_equal(mgr.get_chapter_index(74), 3, "Level 74 maps to Chapter 3 (Quantum Vault)")

	# 2. Chapter metadata
	var ch0: Dictionary = mgr.get_chapter_info(0)
	assert_equal(ch0.get("name"), "Cargo Bay", "Chapter 0 is named Cargo Bay")
	assert_equal(ch0.get("icon"), "📦", "Chapter 0 icon is 📦")
	assert_equal(ch0.get("start_level"), 0, "Chapter 0 starts at 0")
	assert_equal(ch0.get("end_level"), 14, "Chapter 0 ends at 14")

	var ch1: Dictionary = mgr.get_chapter_info(1)
	assert_equal(ch1.get("name"), "Cold Storage", "Chapter 1 is named Cold Storage")
	assert_equal(ch1.get("icon"), "❄", "Chapter 1 icon is ❄")

	var ch2: Dictionary = mgr.get_chapter_info(2)
	assert_equal(ch2.get("name"), "Cyber Depot", "Chapter 2 is named Cyber Depot")
	assert_equal(ch2.get("icon"), "⚡", "Chapter 2 icon is ⚡")

	var ch3: Dictionary = mgr.get_chapter_info(3)
	assert_equal(ch3.get("name"), "Quantum Vault", "Chapter 3 is named Quantum Vault")
	assert_equal(ch3.get("icon"), "⚛️", "Chapter 3 icon is ⚛️")
	assert_equal(ch3.get("start_level"), 50, "Chapter 3 starts at 50")
	assert_equal(ch3.get("end_level"), 74, "Chapter 3 ends at 74")

	# 3. Chapter stars & completion tracking
	assert_equal(mgr.get_chapter_stars(0), 0, "Initial Chapter 0 stars is 0")
	assert_false(mgr.is_chapter_completed(0), "Initial Chapter 0 is not completed")

	mgr.record_level_completion(0, 8, 3, TEST_SAVE_PATH)
	assert_true(mgr.get_chapter_stars(0) >= 1, "Chapter 0 stars updated after completing level 0")
	assert_false(mgr.is_chapter_completed(0), "Chapter 0 not completed until all 15 levels are done")

	mgr.free()


func test_porter_locker_cosmetics() -> void:
	var mgr = SaveManagerScript.new()

	# 1. Defaults
	assert_equal(mgr.selected_worker_skin, "classic", "Default worker skin is 'classic'")
	assert_equal(mgr.selected_crate_skin, "classic_wood", "Default crate skin is 'classic_wood'")
	assert_true(mgr.is_worker_skin_unlocked("classic"), "Classic worker skin is unlocked (0 stars)")
	assert_true(mgr.is_crate_skin_unlocked("classic_wood"), "Classic wood crate is unlocked (0 stars)")

	# 2. Locked status with 0 stars
	assert_false(mgr.is_worker_skin_unlocked("safety_vest"), "Safety Vest is locked initially (needs 25 stars)")
	assert_false(mgr.is_worker_skin_unlocked("mechanic"), "Mechanic uniform is locked initially (needs 45 stars)")
	assert_false(mgr.is_worker_skin_unlocked("foreman"), "Foreman uniform is locked initially (needs 60 stars)")
	assert_false(mgr.is_worker_skin_unlocked("hazmat"), "Hazmat Specialist is locked initially (needs 95 stars)")
	assert_false(mgr.is_worker_skin_unlocked("golden_porter"), "Golden Master is locked initially (needs 100 stars)")
	assert_false(mgr.is_crate_skin_unlocked("steel_container"), "Steel Container is locked initially (needs 40 stars)")
	assert_false(mgr.is_crate_skin_unlocked("cryo_vault"), "Cryo Container is locked initially (needs 65 stars)")
	assert_false(mgr.is_crate_skin_unlocked("hazard_box"), "Hazard Crate is locked initially (needs 80 stars)")
	assert_false(mgr.is_crate_skin_unlocked("luxury_safe"), "Executive Safe is locked initially (needs 140 stars)")

	# 3. Equipping locked item fails
	var equip_locked_ok: bool = mgr.equip_worker_skin("safety_vest")
	assert_false(equip_locked_ok, "Cannot equip locked worker skin")
	assert_equal(mgr.selected_worker_skin, "classic", "Equipped worker skin remains classic")

	# 4. Award stars and unlock thresholds
	for i in range(10): # 10 levels with 3 stars = 30 stars
		mgr.completed_levels[str(i)] = { "stars": 3, "best_moves": 5, "best_pushes": 2 }

	assert_equal(mgr.get_total_stars(), 30, "Total stars is now 30")
	assert_true(mgr.is_worker_skin_unlocked("safety_vest"), "Safety Vest (25 stars) is now unlocked")
	assert_false(mgr.is_crate_skin_unlocked("steel_container"), "Steel Container (40 stars) is still locked")

	# 5. Equipping unlocked skin succeeds
	var equip_ok: bool = mgr.equip_worker_skin("safety_vest")
	assert_true(equip_ok, "Equipping unlocked Safety Vest returns true")
	assert_equal(mgr.selected_worker_skin, "safety_vest", "Equipped worker skin is now safety_vest")

	# 6. Reach 45 stars -> Steel Container & Mechanic unlocked
	for i in range(10, 15): # +5 levels with 3 stars = 45 stars total
		mgr.completed_levels[str(i)] = { "stars": 3, "best_moves": 5, "best_pushes": 2 }
	assert_equal(mgr.get_total_stars(), 45, "Total stars is now 45")
	assert_true(mgr.is_crate_skin_unlocked("steel_container"), "Steel Container (40 stars) is now unlocked")
	assert_true(mgr.is_worker_skin_unlocked("mechanic"), "Workshop Mechanic (45 stars) is now unlocked")
	assert_false(mgr.is_crate_skin_unlocked("cryo_vault"), "Cryo Container (65 stars) is still locked")

	var crate_equip_ok: bool = mgr.equip_crate_skin("steel_container")
	assert_true(crate_equip_ok, "Equipping unlocked Steel Container returns true")
	assert_equal(mgr.selected_crate_skin, "steel_container", "Equipped crate skin is now steel_container")

	# 7. Persistence
	mgr.save_data(TEST_SAVE_PATH)
	var mgr2 = SaveManagerScript.new()
	mgr2.load_data(TEST_SAVE_PATH)
	assert_equal(mgr2.selected_worker_skin, "safety_vest", "Equipped worker skin persisted across save/load")
	assert_equal(mgr2.selected_crate_skin, "steel_container", "Equipped crate skin persisted across save/load")

	# 8. Reset restores defaults
	mgr2.reset_all_progress(TEST_SAVE_PATH)
	assert_equal(mgr2.selected_worker_skin, "classic", "Reset restores default classic worker skin")
	assert_equal(mgr2.selected_crate_skin, "classic_wood", "Reset restores default classic crate skin")

	mgr.free()
	mgr2.free()


func test_breakout_hit_engine() -> void:
	var mgr = SaveManagerScript.new()
	mgr.reset_all_progress(TEST_SAVE_PATH)

	# 1. Level Skip Lifeline
	assert_equal(mgr.unlocked_level, 0, "Initial unlocked level is 0")
	var skip_res: bool = mgr.skip_level(0)
	assert_true(skip_res, "skip_level(0) returns true")
	assert_equal(mgr.unlocked_level, 1, "Level 1 is now unlocked via Level Skip")
	assert_equal(mgr.last_played_level, 1, "Last played level updated to 1")

	# 2. Star Vault Milestones
	assert_equal(mgr.get_all_star_vaults().size(), 9, "All 9 Star Vault milestones defined")
	assert_equal(mgr.get_unclaimed_star_vaults().size(), 0, "No unclaimed vaults with 0 stars")
	assert_false(mgr.is_star_vault_claimed(0), "Bronze Vault is unclaimed initially")

	# Award 15 stars (enough for tier 0 Bronze Supply Cache)
	for i in range(5):
		mgr.completed_levels[str(i)] = { "stars": 3, "best_moves": 4, "best_pushes": 2 }
	assert_equal(mgr.get_total_stars(), 15, "Total stars is now 15")

	var unclaimed: Array[Dictionary] = mgr.get_unclaimed_star_vaults()
	assert_equal(unclaimed.size(), 1, "Exactly 1 unclaimed vault available at 15 stars")
	assert_equal(unclaimed[0]["index"], 0, "Unclaimed vault is tier 0 (Bronze)")

	var initial_hints: int = mgr.get_hints_remaining()
	var reward: Dictionary = mgr.claim_star_vault(0)
	assert_false(reward.is_empty(), "claim_star_vault(0) succeeded")
	assert_true(mgr.is_star_vault_claimed(0), "Bronze Vault marked as claimed")
	assert_equal(mgr.get_hints_remaining(), initial_hints + 5, "Bronze Vault awarded +5 hints")

	# Attempt duplicate claim
	var dup_reward: Dictionary = mgr.claim_star_vault(0)
	assert_true(dup_reward.is_empty(), "Duplicate vault claim prevented")

	# Claim 80-star Hazard Freight Vault (tier 4) -> unlocks and equips hazard_box
	# Claim 100-star Golden Master Vault (tier 5) -> unlocks and equips golden_porter
	for i in range(5, 34):
		mgr.completed_levels[str(i)] = { "stars": 3, "best_moves": 4, "best_pushes": 2 }
	assert_true(mgr.get_total_stars() >= 100, "Total stars >= 100 for tier 4 & tier 5 Vaults")
	var haz_reward: Dictionary = mgr.claim_star_vault(4)
	assert_false(haz_reward.is_empty(), "claim_star_vault(4) succeeded at 80+ stars")
	assert_true(mgr.is_crate_skin_unlocked("hazard_box"), "hazard_box unlocked at 80 stars")
	assert_equal(mgr.selected_crate_skin, "hazard_box", "hazard_box auto-equipped upon claiming tier 4 Hazard Freight Vault")
	var gold_reward: Dictionary = mgr.claim_star_vault(5)
	assert_false(gold_reward.is_empty(), "claim_star_vault(5) succeeded at 100 stars")
	assert_true(mgr.is_worker_skin_unlocked("golden_porter"), "golden_porter unlocked at 100 stars")
	assert_equal(mgr.selected_worker_skin, "golden_porter", "golden_porter auto-equipped upon claiming Golden Master Vault")

	# 3. Daily Warehouse Shift Challenge
	var daily_info: Dictionary = mgr.get_daily_challenge_info()
	assert_false(daily_info["date"].is_empty(), "Daily challenge has valid date string")
	assert_true(daily_info["level_index"] >= 5 and daily_info["level_index"] <= 44, "Daily challenge selects curated level")
	assert_equal(daily_info["streak"], 0, "Initial daily streak is 0")
	assert_false(daily_info["is_completed"], "Daily challenge not completed initially")

	var daily_res: Dictionary = mgr.record_daily_challenge_completed()
	assert_true(daily_res["is_completed"], "Daily challenge marked completed")
	assert_equal(daily_res["streak"], 1, "Daily streak incremented to 1")
	assert_equal(mgr.get_hints_remaining(), initial_hints + 5 + 3, "Daily completion awarded +3 hints")

	# Duplicate completion on same day should not double-increment streak
	var dup_daily: Dictionary = mgr.record_daily_challenge_completed()
	assert_equal(dup_daily["streak"], 1, "Duplicate daily completion preserves streak")

	# 4. Persistence across save/load
	mgr.save_data(TEST_SAVE_PATH)
	var mgr2 = SaveManagerScript.new()
	mgr2.load_data(TEST_SAVE_PATH)
	assert_true(mgr2.is_star_vault_claimed(0), "Claimed Star Vault persisted across save/load")
	assert_equal(mgr2.daily_challenge_streak, 1, "Daily streak persisted across save/load")
	assert_true(mgr2.daily_challenge_completed, "Daily completion flag persisted across save/load")
	assert_equal(mgr2.unlocked_level, 1, "Level skip progression persisted across save/load")
	mgr2.tap_to_walk_enabled = false
	mgr2.save_data(TEST_SAVE_PATH)
	var mgr3 = SaveManagerScript.new()
	mgr3.load_data(TEST_SAVE_PATH)
	assert_false(mgr3.tap_to_walk_enabled, "tap_to_walk_enabled setting persisted cleanly across save/load")
	mgr3.free()

	# 5. Reset clears breakout states
	mgr2.reset_all_progress(TEST_SAVE_PATH)
	assert_false(mgr2.is_star_vault_claimed(0), "Star vaults reset on progress reset")
	assert_equal(mgr2.daily_challenge_streak, 0, "Daily streak reset on progress reset")
	assert_false(mgr2.daily_challenge_completed, "Daily completion reset on progress reset")

	mgr.free()
	mgr2.free()




func test_phase2_coaching_flags() -> void:
	_cleanup_test_file()
	var mgr = SaveManagerScript.new()
	assert_false(mgr.has_completed_tutorial, "has_completed_tutorial defaults to false")
	assert_false(mgr.has_seen_deadlock_tip, "has_seen_deadlock_tip defaults to false")

	mgr.has_completed_tutorial = true
	mgr.has_seen_deadlock_tip = true
	assert_true(mgr.save_data(TEST_SAVE_PATH), "Saved Phase 2 coaching flags")

	var mgr_reload = SaveManagerScript.new()
	assert_true(mgr_reload.load_data(TEST_SAVE_PATH), "Loaded Phase 2 coaching flags")
	assert_true(mgr_reload.has_completed_tutorial, "has_completed_tutorial persists across reload")
	assert_true(mgr_reload.has_seen_deadlock_tip, "has_seen_deadlock_tip persists across reload")

	mgr_reload.reset_all_progress(TEST_SAVE_PATH)
	assert_false(mgr_reload.has_completed_tutorial, "reset_all_progress clears has_completed_tutorial")
	assert_false(mgr_reload.has_seen_deadlock_tip, "reset_all_progress clears has_seen_deadlock_tip")
	mgr.free()
	mgr_reload.free()
	_cleanup_test_file()


func test_regression_guards() -> void:
	_cleanup_test_file()
	var mgr = SaveManagerScript.new()
	mgr.reset_all_progress(TEST_SAVE_PATH)

	# 1. Multi-day gap resets streak even if previous logged day was completed
	mgr.daily_challenge_date = "2020-01-01"
	mgr.daily_challenge_completed = true
	mgr.daily_challenge_streak = 7
	var gap_info: Dictionary = mgr.get_daily_challenge_info()
	assert_equal(gap_info["streak"], 0, "Multi-day gap resets completed streak to 0")
	assert_false(gap_info["is_completed"], "New day clears completed flag")

	# 2. Unlock level and skip cap at 74
	mgr.unlock_level(99)
	assert_equal(mgr.unlocked_level, 74, "unlocked_level capped at 74 (max index)")
	mgr.skip_level(74)
	assert_equal(mgr.last_played_level, 74, "skip_level caps last_played_level at 74")

	# 3. Crate push undo sync
	mgr.total_crates_pushed = 5
	mgr.undo_crate_push()
	assert_equal(mgr.total_crates_pushed, 4, "undo_crate_push decrements counter cleanly")
	mgr.total_crates_pushed = 0
	mgr.undo_crate_push()
	assert_equal(mgr.total_crates_pushed, 0, "undo_crate_push never goes below 0")

	mgr.free()
	_cleanup_test_file()


func test_campaign_difficulty_escalation() -> void:
	var mgr = SaveManagerScript.new()
	assert_equal(mgr.OPTIMAL_MOVES.size(), 75, "Campaign defines optimal moves for all 75 levels")
	assert_equal(mgr.get_optimal_moves(0), 9, "Level 1 optimal moves preserved at 9")
	assert_equal(mgr.get_optimal_moves(74), 170, "Level 75 grand finale optimal moves preserved at 170")

	var ch_sums: Array[float] = [0.0, 0.0, 0.0, 0.0]
	var ch_counts: Array[int] = [0, 0, 0, 0]
	for i in range(75):
		var cidx: int = mgr.get_chapter_index(i)
		ch_sums[cidx] += float(mgr.get_optimal_moves(i))
		ch_counts[cidx] += 1
	var avg0: float = ch_sums[0] / float(ch_counts[0])
	var avg1: float = ch_sums[1] / float(ch_counts[1])
	var avg2: float = ch_sums[2] / float(ch_counts[2])
	var avg3: float = ch_sums[3] / float(ch_counts[3])
	assert_true(avg1 > avg0, "Chapter 1 avg optimal moves (%.1f) exceeds Chapter 0 (%.1f)" % [avg1, avg0])
	assert_true(avg2 > avg1, "Chapter 2 avg optimal moves (%.1f) exceeds Chapter 1 (%.1f)" % [avg2, avg1])
	assert_true(avg3 > avg2, "Chapter 3 avg optimal moves (%.1f) exceeds Chapter 2 (%.1f)" % [avg3, avg2])
	mgr.free()
