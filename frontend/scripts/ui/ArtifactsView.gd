extends Control

@onready var equipped_list = $VBox/Equipped/List
@onready var inventory_list = $VBox/Inventory/List
@onready var status_label = $VBox/StatusLabel

# Cache
var _equipped_artifact = null
var _inventory_artifacts = []

func _ready():
	GameManager.equipment_updated.connect(_on_state_updated)
	GameManager.inventory_updated.connect(_on_state_updated)
	NetworkManager.packet_received.connect(_on_packet_received)

	_refresh()

func _on_state_updated(_data):
	_refresh()

func _refresh():
	_refresh_equipped()
	_refresh_inventory()

func _refresh_equipped():
	equipped_list.clear()
	_equipped_artifact = null

	var eq = GameManager.current_equipment
	if eq.has("companion"):
		var item = eq["companion"]
		if item:
			_equipped_artifact = item
			var text = "%s" % item.get("name", item.get("id"))
			# Check active state if possible, or just show name
			equipped_list.add_item(text)

	if equipped_list.item_count == 0:
		equipped_list.add_item("[No Companion Equipped]")

func _refresh_inventory():
	inventory_list.clear()
	_inventory_artifacts.clear()

	var inv = GameManager.current_inventory
	# Filter for artifacts (slot_type == 'companion')
	# We rely on 'type' or checking if it fits the slot.
	# The protocol might not send full ItemDefinition for every item in inventory.
	# However, we can check known IDs or wait for richer inventory data.
	# Assuming GameManager has access to some item db or the inventory payload contains 'slot_type'.
	# Current Inventory payload: list of {id, count, name, type, slot_type...} if extended.
	# If not extended, we might only have IDs.

	for item in inv:
		# Check if it is a companion artifact
		# We'll assume the backend sends 'slot_type' in inventory update OR we infer it.
		# For now, let's assume items with 'artifact' in ID or name are artifacts,
		# OR check 'slot_type' if available.
		if item.get("slot_type") == "companion":
			_inventory_artifacts.append(item)
			var text = "%s (x%d)" % [item.get("name", item.get("id")), item.get("count", 1)]
			inventory_list.add_item(text)

func _on_equip_btn_pressed():
	var selected = inventory_list.get_selected_items()
	if selected.size() == 0:
		status_label.text = "Select an artifact from inventory."
		return

	var idx = selected[0]
	if idx >= _inventory_artifacts.size():
		return

	var item = _inventory_artifacts[idx]
	status_label.text = "Equipping %s..." % item.get("name")

	NetworkManager.send_command("EQUIP_ITEM", {
		"item_id": item.get("id"),
		"slot": "companion"
	})

func _on_unequip_btn_pressed():
	if not _equipped_artifact:
		status_label.text = "No artifact equipped."
		return

	status_label.text = "Unequipping..."
	NetworkManager.send_command("UNEQUIP_ITEM", {
		"slot": "companion"
	})

func _on_packet_received(type: String, payload: Dictionary):
	match type:
		"EQUIP_ITEM_RESULT", "UNEQUIP_ITEM_RESULT":
			if payload.get("success"):
				status_label.text = payload.get("message", "Success")
			else:
				status_label.text = "Error: " + payload.get("message", "Unknown")
