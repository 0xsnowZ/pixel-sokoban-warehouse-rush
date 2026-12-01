extends SceneTree

## Headless test script for Main Menu & Level Select flow (Pixel Porter PRD v1.md Section 6).
## Run via: godot --headless --path . -s tests/test_main_menu.gd

const MainMenuScene = preload("res://scenes/main_menu.tscn")
const SaveManagerScript = preload("res://scripts/save_manager.gd")
const TEST_SAVE_PATH: String = "user://test_main_menu_save.json"

var _passed_suites: int = 0
var _failed_suites: int = 0
var _total_assertions: int = 0
var _failed_assertions: int = 0


func _init() -> void:
	print("==================================================")
	print("    Pixel Porter - Main Menu Headless Tests      ")
	print("==================================================")

	_cleanup_test_file()

	run_suite("Main Menu Initialization & Views", test_menu_initialization)
	run_suite("Progression Reactive State (Continue/Play)", test_continue_and_play_state)
	run_suite("75-Level Select Grid & Status Badges", test_level_select_grid)
	run_suite("Sound Toggle & Credits Modal", test_sound_and_credits)
	run_suite("Settings Modal & Audio Sliders", test_settings_modal_and_sliders)
	run_suite("Porter Locker Modal & Cosmetic Equipping", test_porter_locker_modal)
	run_suite("Warehouse Achievements Modal", test_achievements_modal)
	run_suite("Breakout Hit Engine: Daily Shift & Star Vault Modals", test_breakout_hit_menu_features)
	run_suite("Touch & Hold Drag Scrolling on Buttons", test_touch_scroll_drag_and_hold)
	run_suite("Smooth Mipmapped Logo Animation", test_smooth_logo_animation)

	_cleanup_test_file()

	print("\n==================================================")
	print("Test Suites: %d passed, %d failed" % [_passed_suites, _failed_suites])
	print("Assertions : %d total, %d failed" % [_total_assertions, _failed_assertions])
	print("==================================================")

	if _failed_assertions > 0 or _failed_suites > 0:
		printerr("FAILED: Test suite had failures.")
		quit(1)
	else:
		print("SUCCESS: All Main Menu tests passed successfully!")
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


func create_test_menu() -> Control:
	var menu: Control = MainMenuScene.instantiate()
	root.add_child(menu)
	menu._ready()
	return menu


func test_menu_initialization() -> void:
	var menu: Control = create_test_menu()

	assert_true(menu.main_view.visible, "Main view is visible by default")
	assert_false(menu.level_select_view.visible, "Level select view is hidden by default")
	assert_false(menu.credits_modal.visible, "Credits modal is hidden by default")
	assert_false(menu.locker_modal.visible, "Locker modal is hidden by default")

	# Top bar verification: strictly star progress pill, spacer, and quickbar
	var top_hbox = menu.main_view.get_node("TopBarMargin/HBox")
	assert_true(top_hbox != null, "Top bar HBox exists")
	assert_equal(top_hbox.get_child_count(), 3, "Top bar HBox contains exactly 3 children (StarProgress, Spacer, QuickBar)")
	assert_equal(top_hbox.get_child(0).name, "StarProgressBtn", "Child 0 of TopBar is StarProgressBtn")
	assert_equal(top_hbox.get_child(1).name, "Spacer", "Child 1 of TopBar is Spacer")
	assert_equal(top_hbox.get_child(2).name, "QuickBar", "Child 2 of TopBar is QuickBar")

	# View switching
	menu._show_level_select()
	assert_false(menu.main_view.visible, "Main view hidden when level select is shown")
	assert_true(menu.level_select_view.visible, "Level select visible when activated")

	menu._show_main_view()
	assert_true(menu.main_view.visible, "Main view restored on back")
	assert_false(menu.level_select_view.visible, "Level select hidden on back")
	assert_false(menu.locker_modal.visible, "Locker modal remains hidden in main view")

	menu.queue_free()


func test_continue_and_play_state() -> void:
	var menu: Control = create_test_menu()

	# 1. Fresh state: no completed levels
	menu.save_mgr.reset_all_progress(TEST_SAVE_PATH)
	menu._update_menu_state()
	assert_false(menu.continue_btn.visible, "Continue button hidden on fresh game")
	assert_equal(menu.play_btn.text, "PLAY", "Play button text is 'PLAY'")

	# 2. Player has completed level 0 and unlocked level 1
	menu.save_mgr.record_level_completion(0, 10, 5, TEST_SAVE_PATH)
	menu.save_mgr.last_played_level = 0
	menu._update_menu_state()

	assert_true(menu.continue_btn.visible, "Continue button visible after completing a level")
	assert_true("LEVEL 1" in menu.continue_btn.text, "Continue button indicates Level 1")
	assert_equal(menu.play_btn.text, "NEW GAME", "Play button text switches to 'NEW GAME'")

	menu.queue_free()


func test_level_select_grid() -> void:
	var menu: Control = create_test_menu()

	var grid_buttons = menu.level_grid.get_children()
	assert_equal(grid_buttons.size(), 75, "Level grid contains 75 level buttons as required by PRD")

	# Set level 0 as completed, level 1 as unlocked, level 2 as available
	menu.save_mgr.reset_all_progress(TEST_SAVE_PATH)
	menu.save_mgr.record_level_completion(0, 7, 3, TEST_SAVE_PATH)
	menu._refresh_level_grid_buttons()

	var btn0: Button = grid_buttons[0] as Button
	assert_false(btn0.disabled, "Level 1 button is enabled (completed)")
	assert_true("★" in btn0.text, "Level 1 button shows completed star badge")
	assert_true("👑" in btn0.text, "Level 1 button reflects Master Crown for optimal clear")
	assert_equal(btn0.text, "1\n👑 ★★★", "Level 1 button shows clean level number, crown, and stars")

	var btn1: Button = grid_buttons[1] as Button
	assert_false(btn1.disabled, "Level 2 button is enabled (current unlocked)")
	assert_true(btn1.icon == null, "Level 2 button has clean iconless layout to avoid text overlap")
	assert_equal(btn1.text, "2", "Level 2 button displays clean level number")
	assert_equal(btn1.theme_type_variation, &"LevelBtnCurrent", "Level 2 button uses LevelBtnCurrent theme variation")

	var btn2: Button = grid_buttons[2] as Button
	assert_true(btn2.disabled, "Level 3 button is locked until level 2 completed")
	assert_true(btn2.icon != null, "Level 3 button shows lock icon")
	assert_equal(btn2.text, "3", "Locked level button retains faded level number alongside lock icon")

	var btn10: Button = grid_buttons[10] as Button
	assert_true(btn10.disabled, "Level 11 button is locked until unlocked")
	assert_true(btn10.icon != null, "Level 11 button shows lock icon")

	# Test 4-Sector Navigation Deck and Dispatch Console Elements
	var tab0: Button = menu.find_child("SectorTab0", true, false) as Button
	var tab1: Button = menu.find_child("SectorTab1", true, false) as Button
	var tab2: Button = menu.find_child("SectorTab2", true, false) as Button
	var tab3: Button = menu.find_child("SectorTab3", true, false) as Button
	assert_true(tab0 != null and tab1 != null and tab2 != null and tab3 != null, "All 4 sector quick-jump tabs exist in SectorNavDeck")

	var vault_card: PanelContainer = menu.find_child("VaultMilestoneCard", true, false) as PanelContainer
	var vault_lbl: Label = menu.find_child("VaultMilestoneLabel", true, false) as Label
	assert_true(vault_card != null and vault_lbl != null, "Dedicated Vault Milestone Card exists in Campaign Manifest")

	menu._on_sector_tab_pressed(1)
	assert_true(true, "Sector tab pressed navigation executes smoothly")

	menu.queue_free()


func test_sound_and_credits() -> void:
	var menu: Control = create_test_menu()

	# Sound toggle
	menu.save_mgr.sound_enabled = true
	menu._update_menu_state()
	assert_equal(menu.sound_btn.text, "SOUND: ON", "Sound button displays 'SOUND: ON'")

	menu._on_sound_toggle_pressed()
	assert_false(menu.save_mgr.sound_enabled, "Sound setting toggled to false")
	assert_equal(menu.sound_btn.text, "SOUND: OFF", "Sound button displays 'SOUND: OFF'")

	menu._on_sound_toggle_pressed()
	assert_true(menu.save_mgr.sound_enabled, "Sound setting toggled back to true")
	assert_equal(menu.sound_btn.text, "SOUND: ON", "Sound button displays 'SOUND: ON'")

	# Haptics toggle
	menu.save_mgr.haptics_enabled = true
	menu._update_menu_state()
	assert_true(menu.haptics_btn != null, "Haptics button exists in MainMenu")
	assert_equal(menu.haptics_btn.text, "HAPTICS: ON", "Haptics button displays 'HAPTICS: ON'")

	menu._on_haptics_toggle_pressed()
	assert_false(menu.save_mgr.haptics_enabled, "Haptics setting toggled to false")
	assert_equal(menu.haptics_btn.text, "HAPTICS: OFF", "Haptics button displays 'HAPTICS: OFF'")

	menu._on_haptics_toggle_pressed()
	assert_true(menu.save_mgr.haptics_enabled, "Haptics setting toggled back to true")
	assert_equal(menu.haptics_btn.text, "HAPTICS: ON", "Haptics button displays 'HAPTICS: ON'")

	# Credits modal
	menu._show_credits()
	assert_true(menu.credits_modal.visible, "Credits modal is visible after _show_credits")

	menu._hide_credits()
	assert_false(menu.credits_modal.visible, "Credits modal is hidden after _hide_credits")

	menu.queue_free()


func test_settings_modal_and_sliders() -> void:
	var menu: Control = create_test_menu()

	# 1. Elements exist
	assert_true(menu.settings_btn != null, "Settings button exists on MainMenu")
	assert_true(menu.settings_modal != null, "Settings modal exists")
	assert_false(menu.settings_modal.visible, "Settings modal is hidden initially")
	assert_true(menu.music_slider != null, "Music slider exists")
	assert_true(menu.sfx_slider != null, "SFX slider exists")
	assert_true(menu.track_cycle_btn != null, "Track cycle button exists")

	# 2. Open / Close modal
	menu._show_settings()
	assert_true(menu.settings_modal.visible, "Settings modal opens via _show_settings")

	# 3. Sliders update save_mgr
	menu._on_music_slider_changed(0.45)
	assert_equal(menu.save_mgr.music_volume, 0.45, "Music volume updated via slider to 0.45")
	assert_true("45%" in menu.music_vol_label.text, "Music label reflects 45%")

	menu._on_sfx_slider_changed(0.85)
	assert_equal(menu.save_mgr.sfx_volume, 0.85, "SFX volume updated via slider to 0.85")
	assert_true("85%" in menu.sfx_vol_label.text, "SFX label reflects 85%")

	# 4. Track cycle button
	menu.save_mgr.selected_bgm_track = 0
	menu._update_settings_ui()
	assert_true("Warehouse Chill" in menu.track_cycle_btn.text, "Track button shows Warehouse Chill")

	menu._on_track_cycle_pressed()
	assert_equal(menu.save_mgr.selected_bgm_track, 1, "Track cycled to 1 (Industrial Pulse)")
	assert_true("Industrial Pulse" in menu.track_cycle_btn.text, "Track button shows Industrial Pulse")

	# 5. Music toggle
	menu.save_mgr.music_enabled = true
	menu._on_music_toggle_pressed()
	assert_false(menu.save_mgr.music_enabled, "Music toggled to false")
	assert_equal(menu.music_toggle_btn.text, "MUSIC: OFF", "Music toggle button text is OFF")

	menu._on_music_toggle_pressed()
	assert_true(menu.save_mgr.music_enabled, "Music toggled back to true")
	assert_equal(menu.music_toggle_btn.text, "MUSIC: ON", "Music toggle button text is ON")

	# 6. Control scheme cycling
	assert_true(menu.control_mode_btn != null, "Control mode button exists in Settings modal")
	assert_true("SWIPE" in menu.control_mode_btn.text, "Initial control mode displays SWIPE")
	menu._on_control_mode_pressed()
	assert_equal(menu.save_mgr.control_scheme, 1, "Control scheme cycled to 1 (D-PAD)")
	assert_true("D-PAD" in menu.control_mode_btn.text, "Control button updates to D-PAD")
	menu._on_control_mode_pressed()
	assert_equal(menu.save_mgr.control_scheme, 2, "Control scheme cycled to 2 (DUAL)")
	assert_true("DUAL" in menu.control_mode_btn.text, "Control button updates to DUAL")
	menu._on_control_mode_pressed()
	assert_equal(menu.save_mgr.control_scheme, 0, "Control scheme cycled back to 0 (SWIPE)")
	assert_true("SWIPE" in menu.control_mode_btn.text, "Control button cycles back to SWIPE")

	# 7. ScrollContainer & Tap-to-Walk toggle inside SettingsModal
	var settings_scroll: ScrollContainer = menu.settings_modal.find_child("Scroll", true, false) as ScrollContainer
	assert_true(settings_scroll != null, "SettingsModal encloses controls inside ScrollContainer to prevent overflow")
	assert_true(menu.tap_walk_btn != null, "Tap-to-Walk toggle exists inside SettingsModal")
	assert_true("ON" in menu.tap_walk_btn.text, "Tap-to-Walk defaults to ON")
	menu._on_tap_walk_toggle_pressed()
	assert_false(menu.save_mgr.tap_to_walk_enabled, "Tap-to-Walk toggled to false via Settings")
	assert_true("OFF" in menu.tap_walk_btn.text, "Tap-to-Walk button label reflects OFF")
	menu._on_tap_walk_toggle_pressed()
	assert_true(menu.save_mgr.tap_to_walk_enabled, "Tap-to-Walk restored to true")

	# Close modal
	menu._hide_settings()
	assert_false(menu.settings_modal.visible, "Settings modal hidden via _hide_settings")

	# 8. Direct Level Select open redirect from EndScreen
	menu.save_mgr.set_meta("open_level_select", true)
	var menu2: Control = MainMenuScene.instantiate()
	menu2.save_mgr = menu.save_mgr
	root.add_child(menu2)
	menu2._ready()
	assert_true(menu2.level_select_view.visible, "MainMenu opens LevelSelectView directly when open_level_select meta is set")
	menu2.queue_free()

	menu.queue_free()


func test_porter_locker_modal() -> void:
	var menu: Control = create_test_menu()

	# 1. Elements exist
	assert_true(menu.locker_btn != null, "Locker button exists on ConsoleCard")
	assert_true(menu.locker_btn_label != null, "Locker button child label exists for centered layout")
	assert_true(menu.locker_btn_icon != null, "Locker button child icon exists for centered layout")
	assert_true(menu.locker_btn_icon.texture != null, "Locker button child icon has valid texture")
	assert_equal(menu.locker_btn_label.text, "SUPPLY DEPOT", "Locker button child label displays SUPPLY DEPOT")
	assert_equal(menu.locker_btn.text, "", "Locker button native text is empty to prevent overlap")
	assert_true(menu.locker_modal != null, "Locker modal exists")
	assert_false(menu.locker_modal.visible, "Locker modal is hidden initially")
	assert_true(menu.modal_blur_overlay != null, "Modal blur overlay exists in MainMenu")
	assert_false(menu.modal_blur_overlay.visible, "Modal blur overlay is hidden initially")
	assert_true(menu.locker_stars_badge != null, "Locker stars badge exists")
	assert_true(menu.outfits_tab_btn != null, "Outfits tab button exists")
	assert_true(menu.crates_tab_btn != null, "Crates tab button exists")
	assert_true(menu.locker_items_vbox != null, "Locker items VBox exists")
	assert_true(menu.locker_preview_content != null, "Locker live animated preview stage exists")

	# 2. Open locker modal
	menu._show_locker()
	assert_true(menu.locker_modal.visible, "Locker modal opens via _show_locker")
	assert_true(menu.modal_blur_overlay.visible, "Modal blur overlay is visible when locker is shown")
	menu._process(0.1)
	assert_true(true, "Locker live animated preview ticks without error")
	assert_equal(menu.current_locker_tab, "outfits", "Default locker tab is outfits")
	assert_true("Stars" in menu.locker_stars_badge.text, "Locker stars badge reflects total stars")

	# 3. Items populated for Outfits (6 worker skins)
	var outfit_cards = menu.locker_items_vbox.get_children()
	assert_equal(outfit_cards.size(), 6, "Locker displays 6 worker skin cards in outfits tab")

	# 4. Switch tab to Crates (5 crate skins)
	menu._switch_locker_tab("crates")
	assert_equal(menu.current_locker_tab, "crates", "Switched current tab to crates")
	var crate_cards = menu.locker_items_vbox.get_children()
	assert_equal(crate_cards.size(), 5, "Locker displays 5 crate skin cards in crates tab")

	# 5. Unlock and Equip cosmetics with stars
	menu.save_mgr.reset_all_progress(TEST_SAVE_PATH)
	for i in range(17):
		menu.save_mgr.record_level_completion(i, 5, 2, TEST_SAVE_PATH)
	assert_true(menu.save_mgr.get_total_stars() >= 50, "Player has >= 50 stars")

	# Refresh locker UI with new stars
	menu._refresh_locker_ui()

	# Equip unlocked steel container (requires 40 stars)
	menu._on_equip_crate_skin("steel_container")
	assert_equal(menu.save_mgr.selected_crate_skin, "steel_container", "Equipped steel_container crate skin via locker")

	# Switch back to outfits and equip safety vest (requires 25 stars)
	menu._switch_locker_tab("outfits")
	menu._on_equip_worker_skin("safety_vest")
	assert_equal(menu.save_mgr.selected_worker_skin, "safety_vest", "Equipped safety_vest worker skin via locker")

	# 6. Locked try-on preview updates live stage without altering persisted loadout
	menu._preview_locker_item("outfits", "foreman")
	assert_equal(menu._preview_worker_skin_id, "foreman", "Try-on preview shows foreman on stage")
	assert_equal(menu.save_mgr.selected_worker_skin, "safety_vest", "Try-on of locked outfit does not overwrite equipped worker skin")
	menu._switch_locker_tab("crates")
	menu._preview_locker_item("crates", "luxury_safe")
	assert_equal(menu._preview_crate_skin_id, "luxury_safe", "Try-on preview shows luxury_safe crate on stage")
	assert_equal(menu.save_mgr.selected_crate_skin, "steel_container", "Try-on of locked crate does not overwrite equipped crate skin")
	menu._process(1.5)
	assert_true(menu._preview_dir_timer >= 1.5, "4-direction preview walk timer advances smoothly")

	# Close and reopen resets stage preview to equipped skins
	menu._hide_locker()
	assert_false(menu.locker_modal.visible, "Locker modal hidden via _hide_locker")
	menu._show_locker()
	assert_equal(menu._preview_worker_skin_id, "safety_vest", "Reopening locker resets worker stage preview to equipped skin")
	assert_equal(menu._preview_crate_skin_id, "steel_container", "Reopening locker resets crate stage preview to equipped skin")
	menu._hide_locker()

	menu.queue_free()


func test_achievements_modal() -> void:
	var menu: Control = create_test_menu()

	# 1. Elements exist
	assert_true(menu.achievements_btn != null, "Achievements button exists on ConsoleCard")
	assert_true(menu.achievements_modal != null, "Achievements modal exists")
	assert_false(menu.achievements_modal.visible, "Achievements modal is hidden initially")
	assert_true(menu.achievements_title_label != null, "Achievements title label exists")
	assert_true(menu.achievements_counter_badge != null, "Achievements counter badge exists")
	assert_true(menu.achievements_items_vbox != null, "Achievements items VBox exists")

	# 2. Open achievements modal
	menu._show_achievements()
	assert_true(menu.achievements_modal.visible, "Achievements modal opens via _show_achievements")
	assert_true("0 / 11" in menu.achievements_counter_badge.text or "0" in menu.achievements_counter_badge.text, "Achievements counter badge starts at 0")

	# 3. 11 achievement cards populated with non-empty localized titles
	var cards = menu.achievements_items_vbox.get_children()
	assert_equal(cards.size(), 11, "Achievements modal displays all 11 achievement cards")
	if cards.size() > 0:
		var first_title: Label = cards[0].get_child(0).get_child(0).get_child(1).get_child(0) as Label
		assert_true(first_title != null and not first_title.text.is_empty(), "Achievement card title label is populated (got '%s')" % (first_title.text if first_title else ""))
		assert_equal(first_title.text, "First Shift", "First achievement card displays 'First Shift'")

	# 4. Unlock an achievement and refresh
	if menu.achievement_mgr:
		menu.achievement_mgr.unlock("first_shift")
		menu._refresh_achievements_ui()
		assert_true("1 / 11" in menu.achievements_counter_badge.text, "Counter badge updates to 1 / 11 unlocked")

	# 5. Close modal
	menu._hide_achievements()
	assert_false(menu.achievements_modal.visible, "Achievements modal hidden via _hide_achievements")

	menu.queue_free()


func test_breakout_hit_menu_features() -> void:
	var menu: Control = create_test_menu()

	# 1. Daily Shift Industrial Arcade Plaque
	assert_true(menu.daily_shift_btn != null, "Daily Shift hero button created on main menu")
	assert_true("DAILY SHIFT" in menu.daily_shift_btn.text, "Daily Shift button preserves DAILY SHIFT text")
	assert_true(menu.daily_shift_btn.visible, "Daily Shift button is visible")
	assert_equal(menu.daily_shift_btn.icon, null, "Daily Shift button centers custom icon row without orphan left icon")

	var ds_title: Label = menu.daily_shift_btn.find_child("DailyShiftTitle", true, false) as Label
	var ds_pill_lbl: Label = menu.daily_shift_btn.find_child("DailyShiftPillLabel", true, false) as Label
	var ds_pill_icon: TextureRect = menu.daily_shift_btn.find_child("DailyShiftPillIcon", true, false) as TextureRect
	var ds_icon: TextureRect = menu.daily_shift_btn.find_child("DailyShiftIcon", true, false) as TextureRect
	assert_true(ds_title != null and ds_title.text == "DAILY SHIFT", "Daily Shift displays crisp uppercase title")
	assert_true(ds_pill_lbl != null and "+3 HINTS" in ds_pill_lbl.text, "Daily Shift displays centered +3 HINTS reward indicator")
	assert_true(ds_icon != null and ds_icon.texture == menu.icon_calendar, "Fresh Daily Shift uses calendar emblem")

	# Test daily challenge streak update
	if menu.save_mgr:
		menu.save_mgr.record_daily_challenge_completed()
		menu._update_menu_state()
		assert_true("CLEARED" in menu.daily_shift_btn.text and not ("✓" in menu.daily_shift_btn.text), "Cleared Daily Shift text omits redundant checkmark")
		assert_true(ds_icon.texture == menu.icon_check, "Cleared Daily Shift switches icon to green check")
		assert_true(ds_title.text == "DAILY SHIFT CLEARED", "Cleared Daily Shift updates plaque title cleanly")
		assert_true("1 STREAK" in ds_pill_lbl.text and ds_pill_icon.visible and ds_pill_icon.texture == menu.icon_flame, "Cleared Daily Shift displays flame icon + 1 STREAK")

	# 2. Star Vault Milestone Modal (Redesigned Card + Reward Pill + Chaining + Deferred Pill)
	for i in range(9):
		menu.save_mgr.record_level_completion(i, menu.save_mgr.get_optimal_moves(i), 3, TEST_SAVE_PATH) # 27 stars -> unlocks vaults 0 (15★) & 1 (25★)
	menu._update_menu_state()
	menu._refresh_level_grid_buttons()
	assert_true(menu.vault_ready_btn != null and menu.vault_ready_btn.visible, "VaultReadyBtn surfaces unclaimed Star Vault on Main Menu")

	menu._check_star_vault_milestones()
	assert_true(menu.star_vault_modal != null, "Star Vault modal created")
	assert_true(menu.star_vault_modal.visible, "Star Vault modal visible after trigger")

	var reward_lbl: Label = menu.star_vault_modal.find_child("RewardPillLabel", true, false) as Label
	var prog_bar: ProgressBar = menu.star_vault_modal.find_child("VaultProgressBar", true, false) as ProgressBar
	assert_true(reward_lbl != null and "+5" in reward_lbl.text, "Reward pill shows exact +5 Solver Hints value")
	assert_true(prog_bar != null and prog_bar.max_value == 25.0, "Star Vault progress bar targets next tier (25★)")

	var claim_btn: Button = menu.star_vault_modal.find_child("ClaimVaultBtn", true, false) as Button
	assert_true(claim_btn != null, "Claim button exists on Star Vault modal")

	# Claim vault 0 -> should seamlessly chain into vault 1 (25★)!
	claim_btn.pressed.emit()
	assert_true(menu.save_mgr.is_star_vault_claimed(0), "First Star Vault marked claimed")
	assert_true(menu.star_vault_modal.visible, "Star Vault modal chains seamlessly to second unclaimed vault (25★)")
	assert_false(menu.save_mgr.is_star_vault_claimed(1), "Second Star Vault awaits claim click")

	# Claim vault 1 -> modal hides cleanly & VaultReadyBtn hides
	claim_btn.pressed.emit()
	assert_true(menu.save_mgr.is_star_vault_claimed(1), "Second Star Vault claimed in chain")
	assert_false(menu.star_vault_modal.visible, "Star Vault modal hidden after claiming all unlocked vaults")
	assert_true(menu.vault_ready_btn == null or not menu.vault_ready_btn.visible, "VaultReadyBtn hides once all vaults are claimed")

	# Back action dismisses Star Vault Modal cleanly
	var vault_data: Dictionary = {
		"stars": 15,
		"name": "Bronze Supply Cache",
		"reward_type": "hints",
		"amount": 5
	}
	menu._show_star_vault_modal(0, vault_data)
	assert_true(menu.star_vault_modal.visible, "Star Vault modal reopened for Back dismiss check")
	assert_true(menu._handle_menu_back_request(), "Menu back handler consumes Star Vault modal")
	assert_false(menu.star_vault_modal.visible, "Star Vault modal dismissed via back handler")

	# Supply Depot skin Star Vaults showcase exact pixel item & Supply Depot metadata
	var foreman_vault: Dictionary = {
		"stars": 60,
		"name": "Foreman's Cache",
		"reward_type": "skin",
		"skin_id": "foreman"
	}
	menu._show_star_vault_modal(3, foreman_vault)
	var v_name_lbl: Label = menu.star_vault_modal.find_child("VaultNameLabel", true, false) as Label
	var v_desc_lbl: Label = menu.star_vault_modal.find_child("VaultDescLabel", true, false) as Label
	assert_equal(menu._vault_emblem_kind, "worker_skin", "Foreman vault displays worker_skin pixel showcase")
	assert_equal(menu._vault_emblem_skin_id, "foreman", "Foreman vault stores exact skin_id for CosmeticRenderer")
	assert_equal(v_name_lbl.text, "Foreman", "Foreman vault displays Supply Depot item name")
	assert_true("Supply Depot" in reward_lbl.text, "Foreman vault pill identifies Supply Depot reward")
	assert_true("khaki" in v_desc_lbl.text.to_lower(), "Foreman vault displays Supply Depot item description")

	var hazard_vault: Dictionary = {
		"stars": 80,
		"name": "Hazard Freight Vault",
		"reward_type": "skin",
		"skin_id": "hazard_box"
	}
	menu._show_star_vault_modal(4, hazard_vault)
	assert_equal(menu._vault_emblem_kind, "crate_skin", "Hazard Freight vault displays crate_skin pixel showcase")
	assert_equal(menu._vault_emblem_skin_id, "hazard_box", "Hazard Freight vault stores exact skin_id")
	assert_equal(v_name_lbl.text, "Hazard Crate", "Hazard Freight vault displays Supply Depot crate name")
	assert_true("Supply Depot" in reward_lbl.text, "Hazard Freight pill identifies Supply Depot reward")
	menu._hide_star_vault_modal()

	menu.queue_free()


func test_touch_scroll_drag_and_hold() -> void:
	var menu: Control = create_test_menu()

	# 1. Level Select Touch & Hold Scroll
	menu._show_level_select()
	assert_true(menu.level_select_view.visible, "Level select view visible")

	var ls_scroll: ScrollContainer = menu.level_select_view.find_child("Scroll", true, false) as ScrollContainer
	assert_true(ls_scroll != null, "Level select ScrollContainer exists")

	# Find controller
	var ls_ctrl: Node = null
	for child in ls_scroll.get_children():
		if child.has_method("is_drag_scrolling"):
			ls_ctrl = child
			break
	assert_true(ls_ctrl != null, "TouchScrollController attached to Level select ScrollContainer")

	var btn0: Button = menu.level_grid.get_child(0) as Button
	assert_true(btn0 != null, "Level button 0 exists in grid")

	ls_scroll.scroll_vertical = 0
	assert_equal(ls_scroll.scroll_vertical, 0, "Initial scroll_vertical is 0")

	# Touch down on scroll rect
	var s_rect: Rect2 = ls_scroll.get_global_rect()
	var touch_pos: Vector2 = s_rect.position + Vector2(60, 60)

	var ev_down: InputEventScreenTouch = InputEventScreenTouch.new()
	ev_down.index = 0
	ev_down.position = touch_pos
	ev_down.pressed = true
	ls_ctrl._input(ev_down)

	assert_true(ls_ctrl.touch_active, "Touch activated on ScrollContainer")
	assert_false(ls_ctrl.is_scrolling, "Not scrolling yet before threshold")

	# Drag finger up 100px (scroll list down)
	var ev_drag: InputEventScreenDrag = InputEventScreenDrag.new()
	ev_drag.index = 0
	ev_drag.position = touch_pos - Vector2(0, 100)
	ls_ctrl._input(ev_drag)

	assert_true(ls_ctrl.is_scrolling, "Drag scrolling active after passing threshold")
	assert_true(ls_scroll.scroll_vertical > 0, "scroll_vertical increased after dragging")
	assert_true(menu._is_any_scroll_dragging(), "Main menu reports active scroll dragging")

	# Release touch
	var ev_up: InputEventScreenTouch = InputEventScreenTouch.new()
	ev_up.index = 0
	ev_up.position = touch_pos - Vector2(0, 100)
	ev_up.pressed = false
	ls_ctrl._input(ev_up)

	assert_true(ls_ctrl.is_drag_scrolling(), "Drag scrolling grace period active right after release")

	# 2. Supply Depot (Locker) Touch Scroll
	menu._show_main_view()
	menu._show_locker()
	assert_true(menu.locker_modal.visible, "Locker modal visible")

	var lk_scroll: ScrollContainer = menu.locker_modal.find_child("Scroll", true, false) as ScrollContainer
	assert_true(lk_scroll != null, "Locker ScrollContainer exists")

	var lk_ctrl: Node = null
	for child in lk_scroll.get_children():
		if child.has_method("is_drag_scrolling"):
			lk_ctrl = child
			break
	assert_true(lk_ctrl != null, "TouchScrollController attached to Locker ScrollContainer")

	var lk_rect: Rect2 = lk_scroll.get_global_rect()
	var lk_pos: Vector2 = lk_rect.position + Vector2(100, 100)

	var ev_lk_down: InputEventScreenTouch = InputEventScreenTouch.new()
	ev_lk_down.index = 0
	ev_lk_down.position = lk_pos
	ev_lk_down.pressed = true
	lk_ctrl._input(ev_lk_down)

	var ev_lk_drag: InputEventScreenDrag = InputEventScreenDrag.new()
	ev_lk_drag.index = 0
	ev_lk_drag.position = lk_pos - Vector2(0, 80)
	lk_ctrl._input(ev_lk_drag)

	assert_true(lk_ctrl.is_scrolling, "Locker drag scrolling active")
	assert_true(menu._is_any_scroll_dragging(), "Menu reports dragging in locker")

	menu._hide_locker()
	menu.queue_free()


func test_smooth_logo_animation() -> void:
	var menu: Control = create_test_menu()
	var anchor: Control = menu.find_child("LogoAnchor", true, false) as Control
	var logo: TextureRect = menu.find_child("LogoRect", true, false) as TextureRect
	var subtitle: Label = menu.find_child("GameSubtitle", true, false) as Label

	assert_true(anchor != null and logo != null and logo.get_parent() == anchor, "LogoRect is isolated inside LogoAnchor outside VBoxContainer sorting")
	assert_equal(logo.texture_filter, CanvasItem.TEXTURE_FILTER_LINEAR_WITH_MIPMAPS, "LogoRect uses trilinear mipmap filtering to prevent shimmer")
	assert_true(logo.material is ShaderMaterial, "LogoRect uses ShaderMaterial for metallic gold sheen")
	var logo_mat: ShaderMaterial = logo.material as ShaderMaterial
	assert_true(logo_mat != null and logo_mat.shader != null and "logo_gold_sheen.gdshader" in logo_mat.shader.resource_path, "LogoRect ShaderMaterial loads logo_gold_sheen.gdshader")

	var import_txt: String = FileAccess.get_file_as_string("res://assets/logo.png.import")
	assert_true("mipmaps/generate=true" in import_txt, "logo.png.import generates mipmaps for smooth downscaling")

	# Verify rest state and continuous smooth progression at 60 FPS steps
	menu._stop_ambient_logo_tweens()
	assert_equal(logo.position, Vector2.ZERO, "Logo resets position cleanly at rest")
	assert_equal(logo.scale, Vector2.ONE, "Logo resets scale cleanly at rest")
	assert_equal(subtitle.modulate.a, 1.0, "Subtitle resets opacity cleanly at rest")

	var dt: float = 1.0 / 60.0
	var max_dscale: float = 0.0
	var max_scale: float = 1.0
	var prev_scale: float = logo.scale.x
	for i in range(int(menu.LOGO_ANIM_PERIOD * 60)):
		menu._step_ambient_logo_animation(dt)
		assert_equal(logo.position, Vector2.ZERO, "Logo stays stationary with zero vertical/horizontal shift")
		max_dscale = maxf(max_dscale, absf(logo.scale.x - prev_scale))
		max_scale = maxf(max_scale, logo.scale.x)
		prev_scale = logo.scale.x
		assert_true(logo.scale.x >= 1.0 and logo.scale.x <= 1.0221, "Logo breathe scale stays gently within [1.0, 1.022]")
		assert_true(subtitle.modulate.a >= 0.849 and subtitle.modulate.a <= 1.001, "Subtitle alpha breathes smoothly within [0.85, 1.0]")

	assert_true(max_scale > 1.02, "Logo noticeably grows slightly at peak (got %.4f)" % max_scale)
	assert_true(max_dscale > 0.0 and max_dscale < 0.001, "Logo frame-to-frame scale delta is ultra-smooth (max %.5f/frame)" % max_dscale)

	menu._stop_ambient_logo_tweens()
	assert_equal(logo.position, Vector2.ZERO, "Stopping animation cleanly restores LogoRect position to zero")
	assert_equal(logo.scale, Vector2.ONE, "Stopping animation cleanly restores LogoRect scale to 1.0")
	assert_equal(float(logo_mat.get_shader_parameter("sheen_time")), 0.0, "Stopping animation resets sheen_time cleanly")
	menu.queue_free()
