extends Control

@onready var tab_container = $TabContainer

# Enhance Nodes
@onready var enhance_tab = $TabContainer/Enhance
@onready var enhance_item_list = $TabContainer/Enhance/HBox/InventoryList
@onready var enhance_log = $TabContainer/Enhance/HBox/LogLabel
@onready var enhance_btn = $TabContainer/Enhance/HBox/Controls/EnhanceBtn

# Refine Nodes (Built Programmatically)
var refine_item_list: ItemList
var refine_log: Label
var refine_btn: Button
var refine_keep_btn: Button
var refine_discard_btn: Button
var refine_current_label: RichTextLabel
var refine_new_label: RichTextLabel
var refine_controls_vbox: VBoxContainer

# Socket Nodes (Built Programmatically)
var socket_item_list: ItemList
var socket_gem_list: ItemList
var socket_log: Label
var socket_btn: Button

# State
var _current_enhance_items = []
var _current_refine_items = []
var _current_socket_items = []
var _inventory_gems = []

var _refine_pending_entity_id: String = ""

func _ready():
	# Clear placeholders
	_setup_refine_ui()
	_setup_socket_ui()

	# Listen for global game state updates
	GameManager.equipment_updated.connect(_on_equipment_data_updated)
	GameManager.inventory_updated.connect(_on_inventory_updated)

	# Connect NetworkManager signals for results
	NetworkManager.packet_received.connect(_on_packet_received)

	# Initial render if data exists
	_on_equipment_data_updated(GameManager.current_equipment)
	_on_inventory_updated(GameManager.current_inventory)

func _setup_refine_ui():
	var tab = $TabContainer/Refine
	# Remove placeholder label
	for child in tab.get_children():
		child.queue_free()

	var hbox = HBoxContainer.new()
	hbox.layout_mode = 1
	hbox.anchors_preset = 15
	hbox.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	hbox.size_flags_vertical = Control.SIZE_EXPAND_FILL
	tab.add_child(hbox)

	# Left: Item List
	refine_item_list = ItemList.new()
	refine_item_list.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	refine_item_list.size_flags_stretch_ratio = 1.0
	hbox.add_child(refine_item_list)

	# Center: Comparison
	var center_vbox = VBoxContainer.new()
	center_vbox.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	center_vbox.size_flags_stretch_ratio = 2.0
	hbox.add_child(center_vbox)

	var labels_hbox = HBoxContainer.new()
	labels_hbox.size_flags_vertical = Control.SIZE_EXPAND_FILL
	center_vbox.add_child(labels_hbox)

	refine_current_label = RichTextLabel.new()
	refine_current_label.text = "Current Affixes:\n(Select Item)"
	refine_current_label.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	labels_hbox.add_child(refine_current_label)

	refine_new_label = RichTextLabel.new()
	refine_new_label.text = "New Affixes:\n(Pending)"
	refine_new_label.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	labels_hbox.add_child(refine_new_label)

	refine_log = Label.new()
	refine_log.text = "Ready."
	center_vbox.add_child(refine_log)

	# Right: Controls
	refine_controls_vbox = VBoxContainer.new()
	refine_controls_vbox.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	refine_controls_vbox.size_flags_stretch_ratio = 0.5
	refine_controls_vbox.alignment = BoxContainer.ALIGNMENT_CENTER
	hbox.add_child(refine_controls_vbox)

	refine_btn = Button.new()
	refine_btn.text = "Refine"
	refine_btn.pressed.connect(_on_refine_btn_pressed)
	refine_controls_vbox.add_child(refine_btn)

	refine_keep_btn = Button.new()
	refine_keep_btn.text = "Keep New"
	refine_keep_btn.disabled = true
	refine_keep_btn.pressed.connect(_on_refine_confirm_pressed)
	refine_controls_vbox.add_child(refine_keep_btn)

	refine_discard_btn = Button.new()
	refine_discard_btn.text = "Discard New"
	refine_discard_btn.disabled = true
	refine_discard_btn.pressed.connect(_on_refine_discard_pressed)
	refine_controls_vbox.add_child(refine_discard_btn)

	refine_item_list.item_selected.connect(_on_refine_item_selected)

func _setup_socket_ui():
	var tab = $TabContainer/Socket
	for child in tab.get_children():
		child.queue_free()

	var hbox = HBoxContainer.new()
	hbox.layout_mode = 1
	hbox.anchors_preset = 15
	tab.add_child(hbox)

	# 1. Equipment List
	socket_item_list = ItemList.new()
	socket_item_list.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	hbox.add_child(socket_item_list)

	# 2. Gem List (Inventory Filtered)
	socket_gem_list = ItemList.new()
	socket_gem_list.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	hbox.add_child(socket_gem_list)

	# 3. Controls
	var vbox = VBoxContainer.new()
	vbox.alignment = BoxContainer.ALIGNMENT_CENTER
	hbox.add_child(vbox)

	socket_btn = Button.new()
	socket_btn.text = "Embed Gem"
	socket_btn.pressed.connect(_on_socket_btn_pressed)
	vbox.add_child(socket_btn)

	socket_log = Label.new()
	socket_log.text = "Select item and gem."
	vbox.add_child(socket_log)

func _on_equipment_data_updated(equipment: Dictionary):
	_update_enhance_list(equipment)
	_update_refine_list(equipment)
	_update_socket_list(equipment)

func _on_inventory_updated(inventory: Array):
	# Filter gems for socketing
	# Assuming gems have "type": "gem" or similar in config, but here we only have inventory data.
	# Inventory data from broadcast: {id, count, name, slot_type, craftable}
	# We might need to check ID pattern or name.
	# Let's assume ID starts with "gem_" or "item_gem_" or check a known list.
	# Ideally, backend should flag "socketable". For now, we filter by ID string.
	socket_gem_list.clear()
	_inventory_gems.clear()

	for item in inventory:
		if item.get("socketable", false):
			socket_gem_list.add_item("%s (x%d)" % [item.get("name"), item.get("count")])
			_inventory_gems.append(item)

# --- Enhance ---
func _update_enhance_list(equipment: Dictionary):
	enhance_item_list.clear()
	_current_enhance_items.clear()
	for slot in equipment:
		var item = equipment[slot]
		if not item or not item.get("craftable", false): continue

		var level = item.get("data", {}).get("enhancement", {}).get("level", 0)
		enhance_item_list.add_item("%s (+%d) [%s]" % [item.get("name"), level, slot])

		_current_enhance_items.append({
			"slot": slot, "entity_uid": item.get("entity_uid"), "name": item.get("name")
		})

func _on_enhance_btn_pressed():
	var selected = enhance_item_list.get_selected_items()
	if selected.size() == 0: return
	var item = _current_enhance_items[selected[0]]
	enhance_log.text = "Enhancing..."
	NetworkManager.send_command("CRAFT_ENHANCE", {"item_entity_id": item.get("entity_uid")})

# --- Refine ---
func _update_refine_list(equipment: Dictionary):
	refine_item_list.clear()
	_current_refine_items.clear()
	for slot in equipment:
		var item = equipment[slot]
		if not item or not item.get("craftable", false): continue

		refine_item_list.add_item("%s [%s]" % [item.get("name"), slot])
		_current_refine_items.append(item) # Store full item data

func _on_refine_item_selected(idx):
	var item = _current_refine_items[idx]
	var affixes = item.get("data", {}).get("affixes", {}).get("stats", {})
	var text = "Current Affixes:\n"
	if affixes.is_empty():
		text += "(None)"
	else:
		for k in affixes:
			text += "- %s: %.1f\n" % [k, affixes[k]]
	refine_current_label.text = text

	# Reset pending view if switching items
	if item.get("entity_uid") != _refine_pending_entity_id:
		refine_new_label.text = "New Affixes:\n(Pending)"
		_set_refine_pending_mode(false)

func _on_refine_btn_pressed():
	var selected = refine_item_list.get_selected_items()
	if selected.size() == 0: return
	var item = _current_refine_items[selected[0]]

	# Generate client-side seed (optional, but good practice per plan)
	var seed = Time.get_ticks_msec()
	refine_log.text = "Refining..."
	_refine_pending_entity_id = item.get("entity_uid")
	NetworkManager.send_command("CRAFT_REFINE", {"item_entity_id": item.get("entity_uid"), "seed": seed})

func _on_refine_confirm_pressed():
	if _refine_pending_entity_id:
		NetworkManager.send_command("CRAFT_REFINE_CONFIRM", {"item_entity_id": _refine_pending_entity_id})

func _on_refine_discard_pressed():
	if _refine_pending_entity_id:
		NetworkManager.send_command("CRAFT_REFINE_DISCARD", {"item_entity_id": _refine_pending_entity_id})

func _set_refine_pending_mode(is_pending: bool):
	refine_btn.disabled = is_pending
	refine_item_list.mouse_filter = Control.MOUSE_FILTER_IGNORE if is_pending else Control.MOUSE_FILTER_STOP
	refine_keep_btn.disabled = not is_pending
	refine_discard_btn.disabled = not is_pending

# --- Socket ---
func _update_socket_list(equipment: Dictionary):
	socket_item_list.clear()
	_current_socket_items.clear()
	for slot in equipment:
		var item = equipment[slot]
		if not item or not item.get("craftable", false): continue

		# Show sockets info
		var sockets = item.get("data", {}).get("enhancement", {}).get("sockets", [])
		var count = sockets.size()
		# Assuming fixed cap or config cap, hard to know here without config.
		# Just show count.
		socket_item_list.add_item("%s (Sockets: %d)" % [item.get("name"), count])
		_current_socket_items.append(item)

func _on_socket_btn_pressed():
	var sel_item = socket_item_list.get_selected_items()
	var sel_gem = socket_gem_list.get_selected_items()

	if sel_item.size() == 0 or sel_gem.size() == 0:
		socket_log.text = "Select item and gem."
		return

	var item = _current_socket_items[sel_item[0]]
	var gem = _inventory_gems[sel_gem[0]]

	socket_log.text = "Socketing..."
	NetworkManager.send_command("CRAFT_SOCKET", {
		"item_entity_id": item.get("entity_uid"),
		"gem_item_id": gem.get("id")
	})

# --- Network Responses ---
func _on_packet_received(type: String, payload: Dictionary):
	match type:
		"CRAFT_ENHANCE_RESULT":
			if payload.get("success"):
				enhance_log.text = "Success! " + payload.get("message", "")
			else:
				enhance_log.text = "Failed: " + payload.get("message", "")

		"CRAFT_REFINE_RESULT":
			if payload.get("success"):
				refine_log.text = "Rolled new affixes."
				var new_affixes = payload.get("new_affixes", {})
				var text = "New Affixes:\n"
				for k in new_affixes:
					text += "- %s: %.1f\n" % [k, new_affixes[k]]
				refine_new_label.text = text
				_set_refine_pending_mode(true)
			else:
				refine_log.text = "Failed: " + payload.get("message", "")

		"CRAFT_REFINE_CONFIRM_RESULT":
			if payload.get("success"):
				refine_log.text = "Confirmed!"
				_set_refine_pending_mode(false)
				refine_new_label.text = "New Affixes:\n(Pending)"
				# Refresh current label logic will happen on next equipment update broadcast
			else:
				refine_log.text = "Error: " + payload.get("message", "")

		"CRAFT_REFINE_DISCARD_RESULT":
			if payload.get("success"):
				refine_log.text = "Discarded."
				_set_refine_pending_mode(false)
				refine_new_label.text = "New Affixes:\n(Pending)"
			else:
				refine_log.text = "Error: " + payload.get("message", "")

		"CRAFT_SOCKET_RESULT":
			if payload.get("success"):
				socket_log.text = "Success!"
			else:
				socket_log.text = "Failed: " + payload.get("message", "")
