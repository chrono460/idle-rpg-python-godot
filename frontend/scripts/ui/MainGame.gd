extends Control

@onready var view_container = $ViewContainer

# Dictionary to cache instantiated scenes
var views = {}
var reconnect_overlay: Control = null

func _ready():
	GameManager.combat_started.connect(_on_combat_started)

	# Listen to NetworkManager
	NetworkManager.reconnecting.connect(_on_reconnecting)
	NetworkManager.connected.connect(_on_connected_server)
	NetworkManager.reconnect_failed.connect(_on_reconnect_failed)

	# Default view
	change_view("res://scenes/Dashboard.tscn")

func _on_combat_started(combat_log):
	change_view("res://scenes/CombatView.tscn")
	# We need to wait for view to be ready/instantiated
	if views.has("res://scenes/CombatView.tscn"):
		var combat_view = views["res://scenes/CombatView.tscn"]
		combat_view.play_log(combat_log)

func change_view(scene_path: String):
	# Clear current view
	for child in view_container.get_children():
		child.visible = false

	if views.has(scene_path):
		views[scene_path].visible = true
	else:
		var scene = load(scene_path)
		if scene:
			var instance = scene.instantiate()
			view_container.add_child(instance)
			instance.visible = true
			views[scene_path] = instance
		else:
			print("Failed to load scene: ", scene_path)

func _on_bottom_nav_navigate(view_name):
	match view_name:
		"Dashboard":
			change_view("res://scenes/Dashboard.tscn")
		"Inventory":
			change_view("res://scenes/InventoryView.tscn")
		"Character":
			change_view("res://scenes/CharacterView.tscn")
		"Market":
			change_view("res://scenes/MarketView.tscn")
		"SkillTree":
			change_view("res://scenes/SkillTreeView.tscn")
		"Workshop":
			change_view("res://scenes/WorkshopView.tscn")
		"Artifacts":
			change_view("res://scenes/ArtifactsView.tscn")
		"Dungeon":
			change_view("res://scenes/DungeonView.tscn")
		"Sect":
			change_view("res://scenes/SectView.tscn")

func _on_reconnecting(attempt, max_attempts):
	if not reconnect_overlay:
		_create_reconnect_overlay()

	reconnect_overlay.visible = true
	# Move to top
	reconnect_overlay.move_to_front()

	var label = reconnect_overlay.get_node("Label")
	label.text = "Connection lost. Reconnecting... (%d/%d)" % [attempt, max_attempts]

func _on_connected_server():
	if reconnect_overlay:
		reconnect_overlay.visible = false

func _on_reconnect_failed():
	print("Reconnect failed. Returning to login.")
	if reconnect_overlay:
		reconnect_overlay.visible = false
	get_tree().change_scene_to_file("res://scenes/LoginScreen.tscn")

func _create_reconnect_overlay():
	reconnect_overlay = ColorRect.new()
	reconnect_overlay.color = Color(0, 0, 0, 0.8) # Semi-transparent black
	reconnect_overlay.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)

	var label = Label.new()
	label.name = "Label"
	label.text = "Reconnecting..."
	label.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	label.vertical_alignment = VERTICAL_ALIGNMENT_CENTER
	label.set_anchors_and_offsets_preset(Control.PRESET_CENTER)

	reconnect_overlay.add_child(label)

	add_child(reconnect_overlay)
