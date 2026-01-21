extends Control

# Dedicated Inventory View
# Handles grid display, sorting, and discarding.

const InventorySlotScene = preload("res://scenes/InventorySlot.tscn")

# Updated paths for HBoxContainer layout
@onready var grid_container = $VBoxContainer/MarginContainer/HBoxContainer/LeftPanel/ScrollContainer/GridContainer
@onready var equipment_container = $VBoxContainer/MarginContainer/HBoxContainer/RightPanel/EquipmentGrid
@onready var sort_button = $VBoxContainer/Header/SortButton

var current_items: Array = []
var current_equipment: Dictionary = {}

# Define slots we want to display (ordered)
const EQUIPMENT_SLOTS = ["weapon", "offhand", "head", "chest", "legs", "feet", "neck", "ring1", "ring2", "skill_book"]

func _ready():
	GameManager.inventory_updated.connect(_on_inventory_updated)
	GameManager.equipment_updated.connect(_on_equipment_updated)

	# Initial load
	if not GameManager.current_inventory.is_empty():
		_on_inventory_updated(GameManager.current_inventory)

	if not GameManager.current_equipment.is_empty():
		_on_equipment_updated(GameManager.current_equipment)
	else:
		_refresh_equipment_view() # Draw empty slots

	sort_button.pressed.connect(_on_sort_pressed)

func _on_inventory_updated(items: Array):
	if current_items == items:
		return
	current_items = items.duplicate()
	_populate_grid(current_items)

func _on_equipment_updated(equipment: Dictionary):
	# Prevent unnecessary rebuilds (kills tooltips)
	if equipment.hash() == current_equipment.hash():
		return

	current_equipment = equipment.duplicate()
	_refresh_equipment_view()

func _populate_grid(items: Array):
	for child in grid_container.get_children():
		child.queue_free()

	for item in items:
		var slot = InventorySlotScene.instantiate()
		grid_container.add_child(slot)
		slot.setup(item)
		slot.discard_requested.connect(_on_slot_discard_requested)
		slot.equip_requested.connect(_on_slot_equip_requested)
		slot.item_dropped.connect(_on_slot_item_dropped)

func _refresh_equipment_view():
	# Clear
	for child in equipment_container.get_children():
		child.queue_free()

	# Use a Grid Layout for Equipment?
	# The parent 'EquipmentGrid' is a GridContainer (columns=2 in .tscn).
	# We want to display: [Slot Name] on top of [InventorySlot].
	# So for each slot, we create a VBoxContainer, add Label, add InventorySlot.

	for slot_name in EQUIPMENT_SLOTS:
		var item_data = current_equipment.get(slot_name)
		_create_equipment_slot_ui(slot_name, item_data)

func _create_equipment_slot_ui(slot_name: String, item_data):
	var vbox = VBoxContainer.new()
	vbox.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	vbox.alignment = BoxContainer.ALIGNMENT_CENTER

	# 1. Slot Name Label
	var label = Label.new()
	label.text = slot_name.capitalize()
	label.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	label.add_theme_font_size_override("font_size", 12)
	label.modulate = Color(0.8, 0.8, 0.8)
	vbox.add_child(label)

	# 2. InventorySlot (Reusing the component)
	var slot = InventorySlotScene.instantiate()
	vbox.add_child(slot)

	# Setup slot
	# If item_data is null, we still setup the slot to show empty state with border
	slot.setup(item_data, true, slot_name)

	# Connect signals
	slot.unequip_requested.connect(_on_slot_unequip_requested)
	slot.item_dropped.connect(_on_slot_item_dropped) # Enable dropping ONTO equipment slots?

	equipment_container.add_child(vbox)

func _on_slot_discard_requested(item_id, count):
	print("InventoryView: Requesting discard of %s x%d" % [item_id, count])
	NetworkManager.send_command("INVENTORY_DISCARD", {"item_id": item_id, "count": count})

func _on_slot_equip_requested(item_id):
	print("InventoryView: Requesting equip of %s" % item_id)
	NetworkManager.send_command("EQUIP_ITEM", {"item_id": item_id})

func _on_slot_unequip_requested(slot_name):
	print("InventoryView: Requesting unequip of %s" % slot_name)
	NetworkManager.send_command("UNEQUIP_ITEM", {"slot_id": slot_name})

func _on_slot_item_dropped(source_data, target_data):
	# source_data: {item_id, count, source_slot}
	# target_data: {item_id, target_slot}

	var source_slot = source_data.get("source_slot")
	var target_slot = target_data.get("target_slot")

	if not source_slot or not target_slot:
		return

	# Check if this is a drag-to-equip operation
	if not source_slot.is_equipped and target_slot.is_equipped:
		# Dragging FROM Inventory TO Equipment
		print("Drag Equip: %s -> %s" % [source_data.item_id, target_slot.slot_ref])
		# Ideally we check if item fits slot_type, but backend validates anyway.
		# We can send equip command.
		NetworkManager.send_command("EQUIP_ITEM", {"item_id": source_data.item_id})

	elif source_slot.is_equipped and not target_slot.is_equipped:
		# Dragging FROM Equipment TO Inventory (Unequip)
		print("Drag Unequip: %s" % source_slot.slot_ref)
		NetworkManager.send_command("UNEQUIP_ITEM", {"slot_id": source_slot.slot_ref})

	elif not source_slot.is_equipped and not target_slot.is_equipped:
		# Inventory Sort/Reorder (Existing logic)
		if source_slot != target_slot:
			var source_idx = source_slot.get_index()
			var target_idx = target_slot.get_index()
			grid_container.move_child(source_slot, target_idx)

	# Note: Equip to Equip swap is not usually supported directly unless we handle Swap command

func _on_sort_pressed():
	current_items.sort_custom(func(a, b):
		if a["id"] != b["id"]:
			return a["id"] < b["id"]
		return a["count"] > b["count"]
	)
	_populate_grid(current_items)
