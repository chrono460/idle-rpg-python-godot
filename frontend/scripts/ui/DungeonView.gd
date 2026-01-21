extends Control

@onready var stage_list = $StageList

var _dungeons = []

func _ready():
	GameManager.dungeon_list_received.connect(_on_dungeon_list_received)
	GameManager.get_dungeons()

func _on_dungeon_list_received(dungeons):
	_dungeons = dungeons
	stage_list.clear()
	for d in dungeons:
		var label = "%s (Lv. %d)" % [d.get("name", "Unknown"), d.get("recommended_level", 1)]
		stage_list.add_item(label)

func _on_start_battle_pressed():
	var selection = stage_list.get_selected_items()
	if selection.size() > 0:
		var idx = selection[0]
		if idx < _dungeons.size():
			var dungeon = _dungeons[idx]
			print("Starting dungeon: ", dungeon["id"])
			GameManager.start_dungeon(dungeon["id"])
