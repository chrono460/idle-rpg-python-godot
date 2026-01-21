extends Control

@onready var no_sect_panel = $VBoxContainer/NoSectPanel
@onready var in_sect_panel = $VBoxContainer/InSectPanel
@onready var available_sects_list = $VBoxContainer/NoSectPanel/AvailableSectsList
@onready var sect_name_label = $VBoxContainer/InSectPanel/Header/SectName
@onready var sect_rank_label = $VBoxContainer/InSectPanel/Header/SectRank
@onready var contribution_label = $VBoxContainer/InSectPanel/Header/Contribution
@onready var shop_item_list = $VBoxContainer/InSectPanel/ShopPanel/ItemList

var current_shop_items = []
var shop_id = ""

func _ready():
	visibility_changed.connect(_on_visibility_changed)

	# Connect to GameManager signals
	GameManager.sect_info_received.connect(_on_sect_info_received)
	GameManager.sect_join_result.connect(_on_sect_join_result)
	GameManager.sect_leave_result.connect(_on_sect_leave_result)
	GameManager.shop_data_received.connect(_on_shop_data_received)
	GameManager.shop_buy_result.connect(_on_shop_buy_result)

	if visible:
		_request_info()

func _on_visibility_changed():
	if visible:
		_request_info()
		# If we already have a shop_id, refresh it too
		if shop_id != "":
			_request_shop_data()

func _request_info():
	GameManager.request_sect_info()

func _on_sect_info_received(data):
	_update_ui(data)

func _on_sect_join_result(payload):
	if payload["success"]:
		_request_info() # Refresh to see new view
	else:
		print("Failed to join: ", payload["message"])

func _on_sect_leave_result(payload):
	if payload["success"]:
		_request_info()

func _on_shop_data_received(payload):
	if payload["shop_id"] == shop_id:
		_update_shop_list(payload["items"])

func _on_shop_buy_result(payload):
	if payload["success"]:
		print("Bought item!")
		_request_info() # Refresh contribution
		# Also refresh shop data in case stock changed
		if shop_id != "":
			_request_shop_data()
	else:
		print("Buy failed: ", payload["message"])

func _update_ui(data):
	if data["in_sect"]:
		no_sect_panel.visible = false
		in_sect_panel.visible = true

		sect_name_label.text = data["sect_name"]
		sect_rank_label.text = "Rank: " + data["rank_name"]
		contribution_label.text = "Contribution: " + str(data["contribution"])

		if data.has("shop_id") and data["shop_id"]:
			shop_id = data["shop_id"]
			_request_shop_data()
	else:
		no_sect_panel.visible = true
		in_sect_panel.visible = false
		shop_id = ""

		_update_available_sects(data["available_sects"])

func _update_available_sects(sects):
	available_sects_list.clear()
	for sect in sects:
		var text = sect["name"] + "\n" + sect["description"]
		var idx = available_sects_list.add_item(text)
		available_sects_list.set_item_metadata(idx, sect["id"])

func _request_shop_data():
	GameManager.request_shop_data(shop_id)

func _update_shop_list(items):
	shop_item_list.clear()
	current_shop_items = items
	for item in items:
		# Need item name mapping ideally, but server sends limited data
		# Assuming server sends: id, count, price, currency
		var text = "%s x%d\nPrice: %d Contribution" % [item["id"], item["count"], item["price"]]
		shop_item_list.add_item(text)

func _on_join_pressed():
	var selected = available_sects_list.get_selected_items()
	if selected.size() > 0:
		var idx = selected[0]
		var sect_id = available_sects_list.get_item_metadata(idx)
		GameManager.join_sect(sect_id)

func _on_leave_pressed():
	GameManager.leave_sect()

func _on_buy_pressed():
	var selected = shop_item_list.get_selected_items()
	if selected.size() > 0:
		var idx = selected[0]
		# Ensure we map back to the correct slot_index provided by the server
		if idx < current_shop_items.size():
			var item_data = current_shop_items[idx]
			var slot_index = item_data.get("slot_index", idx)
			GameManager.shop_buy(shop_id, slot_index, 1)
