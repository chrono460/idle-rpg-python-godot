extends PanelContainer

signal discard_requested(item_id, count)
signal equip_requested(item_id)
signal unequip_requested(slot_name)
signal item_dropped(source_data, target_data)

var item_id: String
var count: int
var item_data: Dictionary = {}
var is_equipped: bool = false
var slot_ref: String = "" # Used if equipped to know which slot this is

@onready var icon_rect = $MarginContainer/VBoxContainer/Icon
@onready var count_label = $MarginContainer/VBoxContainer/CountLabel
@onready var name_label = $MarginContainer/VBoxContainer/NameLabel

func _ready():
	# Ensure the panel has a stylebox for the outline
	if not get_theme_stylebox("panel"):
		var style = StyleBoxFlat.new()
		style.bg_color = Color(0.1, 0.1, 0.1, 0.8)
		style.border_width_left = 2
		style.border_width_top = 2
		style.border_width_right = 2
		style.border_width_bottom = 2
		style.border_color = Color(0.3, 0.3, 0.3)
		add_theme_stylebox_override("panel", style)

	_update_ui()

func setup(data, equipped: bool = false, slot_name: String = ""):
	is_equipped = equipped
	slot_ref = slot_name

	if data:
		item_data = data
		item_id = data.get("id", "unknown")
		count = data.get("count", 1)
	else:
		item_data = {}
		item_id = ""
		count = 0

	if is_node_ready():
		_update_ui()

func _update_ui():
	# UI Update Logic - Safe to call only when node is ready
	if not is_node_ready():
		return

	# Reset state
	count_label.visible = false
	name_label.text = ""
	icon_rect.texture = null
	tooltip_text = ""

	# Update Border Color based on state
	var style = get_theme_stylebox("panel") as StyleBoxFlat
	if style:
		if is_equipped:
			style.border_color = Color(0.8, 0.6, 0.2) # Gold for equipped
		else:
			style.border_color = Color(0.3, 0.3, 0.3) # Default grey

	if not item_data.is_empty():
		# Set tooltip_text to trigger _make_custom_tooltip
		tooltip_text = "Info"

		# Count
		if count > 1:
			count_label.text = str(count)
			count_label.visible = true
		else:
			count_label.visible = false

		# Name
		var display_name = item_data.get("name", item_id)
		name_label.text = display_name

		# Icon (Placeholder logic)
		# var icon_path = "res://assets/icons/%s.png" % item_id
		# if ResourceLoader.exists(icon_path):
		# 	icon_rect.texture = load(icon_path)
	else:
		# Empty slot
		name_label.text = "Empty"

func _make_custom_tooltip(for_text):
	if item_data.is_empty():
		return null

	var container = PanelContainer.new()
	var vbox = VBoxContainer.new()
	container.add_child(vbox)

	# Title
	var title = Label.new()
	title.text = item_data.get("name", item_id)
	title.add_theme_font_size_override("font_size", 16)
	title.add_theme_color_override("font_color", Color(1, 0.8, 0.2)) # Gold title
	vbox.add_child(title)

	# ID
	var id_label = Label.new()
	id_label.text = "ID: %s" % item_id
	id_label.add_theme_font_size_override("font_size", 10)
	id_label.modulate = Color(0.7, 0.7, 0.7)
	vbox.add_child(id_label)

	var data = item_data.get("data", {})

	# Enhancement
	if data.has("enhancement"):
		var enh = data["enhancement"]
		var level = enh.get("level", 0)
		if level > 0:
			var lvl_label = Label.new()
			lvl_label.text = "Enhancement: +%d" % level
			lvl_label.add_theme_color_override("font_color", Color(0.4, 0.8, 1.0))
			vbox.add_child(lvl_label)

		var sockets = enh.get("sockets", [])
		if not sockets.is_empty():
			var sock_label = Label.new()
			sock_label.text = "Sockets: %s" % str(sockets)
			vbox.add_child(sock_label)

	# Affixes
	if data.has("affixes"):
		var aff = data["affixes"]
		var quality = aff.get("quality", "Common")
		var q_label = Label.new()
		q_label.text = "Quality: %s" % quality.capitalize()

		# Color code quality
		match quality.to_lower():
			"rare": q_label.add_theme_color_override("font_color", Color.CORNFLOWER_BLUE)
			"epic": q_label.add_theme_color_override("font_color", Color.MEDIUM_PURPLE)
			"legendary": q_label.add_theme_color_override("font_color", Color.ORANGE)
			_: q_label.add_theme_color_override("font_color", Color.WHITE)

		vbox.add_child(q_label)

		var stats = aff.get("stats", {})
		for k in stats:
			var stat_label = Label.new()
			stat_label.text = "+ %s: %s" % [k.capitalize(), str(stats[k])]
			vbox.add_child(stat_label)

	return container

func _get_drag_data(at_position):
	if item_data.is_empty():
		return null

	var preview = Label.new()
	preview.text = item_id
	set_drag_preview(preview)
	# Pass source_slot as self so InventoryView knows where it came from
	return { "item_id": item_id, "count": count, "source_slot": self }

func _can_drop_data(at_position, data):
	# Can always try to drop? Logic handles if it's valid swap.
	return data.has("item_id")

func _drop_data(at_position, data):
	emit_signal("item_dropped", data, { "item_id": item_id, "target_slot": self })

func _gui_input(event):
	if event is InputEventMouseButton:
		if event.button_index == MOUSE_BUTTON_RIGHT and event.pressed:
			_show_context_menu()

func _show_context_menu():
	if item_data.is_empty():
		return

	var popup = PopupMenu.new()

	if is_equipped:
		popup.add_item("Unequip", 4)
	else:
		# Check if equipable
		if item_data.has("slot_type") and item_data["slot_type"]:
			popup.add_item("Equip", 3)

		popup.add_item("Discard One", 1)
		popup.add_item("Discard All", 2)

	popup.id_pressed.connect(_on_context_menu_item_selected)
	
	# 关键修改：
	# 1. 使用 get_viewport().get_mouse_position() 获取相对于游戏窗口的鼠标位置
	# 2. 转换为 Vector2i，因为 Window.position 需要整数类型
	popup.position = Vector2i(get_viewport().get_mouse_position())
	# 建议添加这行：菜单关闭后自动销毁，防止内存泄漏（因为你每次点击都 new 了一个新的）
	popup.popup_hide.connect(popup.queue_free)
	add_child(popup)
	popup.popup()

func _on_context_menu_item_selected(id):
	match id:
		1: emit_signal("discard_requested", item_id, 1)
		2: emit_signal("discard_requested", item_id, count)
		3: emit_signal("equip_requested", item_id)
		4: emit_signal("unequip_requested", slot_ref) # Pass slot name for unequip
