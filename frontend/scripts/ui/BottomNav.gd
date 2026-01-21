extends HBoxContainer

signal navigate(view_name)

func _on_dashboard_pressed():
	emit_signal("navigate", "Dashboard")

func _on_inventory_pressed():
	emit_signal("navigate", "Inventory")
  
func _on_character_pressed():
	emit_signal("navigate", "Character")

func _on_market_pressed():
	emit_signal("navigate", "Market")

func _on_skill_tree_pressed():
	emit_signal("navigate", "SkillTree")

func _on_workshop_pressed():
	emit_signal("navigate", "Workshop")

func _on_artifacts_pressed():
	emit_signal("navigate", "Artifacts")

func _on_dungeon_pressed():
	emit_signal("navigate", "Dungeon")

func _on_sect_pressed():
	emit_signal("navigate", "Sect")
