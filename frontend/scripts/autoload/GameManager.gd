extends Node

signal attributes_updated(attrs)
signal progression_updated(progression)
signal inventory_updated(items)
signal equipment_updated(equipment)
signal offline_gains_received(gains)
signal listing_result(result)
signal buy_result(result)
signal auction_listings_received(listings)
signal dungeon_list_received(dungeons)
signal combat_started(combat_log)

# Sect Signals
signal sect_info_received(info)
signal sect_join_result(result)
signal sect_leave_result(result)
signal shop_data_received(data)
signal shop_buy_result(result)

# Skill Signals (Updated Phase 8)
signal skill_tree_data_received(trees, status)
signal skill_tree_update(status)
signal skill_slot_assign_result(result)

# Chat Signals
signal chat_message_received(msg)
signal chat_history_received(msgs)

var current_attributes: Dictionary = {}
var current_progression: Dictionary = {}
var current_inventory: Array = []
var current_equipment: Dictionary = {}
var current_skill_state: Dictionary = {} # Phase 8
var user_id: int = 0
var entity_id: String = ""

func _ready():
	NetworkManager.packet_received.connect(_on_packet_received)
	NetworkManager.connected.connect(_on_connected)
	NetworkManager.disconnected.connect(_on_disconnected)

func login(uid: int):
	user_id = uid
	# Using 127.0.0.1 as required for dev environment
	NetworkManager.connect_to_server("127.0.0.1", 8000, user_id)

func _on_connected():
	print("GameManager: Connection established.")

func _on_disconnected():
	print("GameManager: Connection lost.")

func _on_packet_received(type: String, data: Dictionary):
	match type:
		"WELCOME":
			entity_id = data.get("entity_id", "")
			if data.has("attributes"):
				_update_attributes(data["attributes"])
			if data.has("progression"):
				_update_progression(data["progression"])
			if data.has("equipment"):
				_update_equipment(data["equipment"])
			if data.has("skill_state"):
				_update_skill_state(data["skill_state"])
			print("Welcome! Entity ID: ", entity_id)

		"STATE_UPDATE":
			if data.has("attributes"):
				_update_attributes(data["attributes"])
			if data.has("progression"):
				_update_progression(data["progression"])
			if data.has("inventory"):
				_update_inventory(data["inventory"])
			if data.has("equipment"):
				_update_equipment(data["equipment"])
			if data.has("skill_state"):
				_update_skill_state(data["skill_state"])

		"OFFLINE_GAINS":
			print("Offline gains received: ", data["gains"])
			emit_signal("offline_gains_received", data["gains"])

		"AUCTION_LISTINGS":
			emit_signal("auction_listings_received", data.get("listings", []))

		"AUCTION_LIST_RESULT":
			emit_signal("listing_result", data)

		"AUCTION_BUY_RESULT":
			emit_signal("buy_result", data)

		"SHOP_BUY_RESULT":
			print("Shop buy result: ", data)
			emit_signal("shop_buy_result", data)

		"SHOP_DATA":
			emit_signal("shop_data_received", data)

		"SECT_INFO_RESULT":
			emit_signal("sect_info_received", data)

		"SECT_JOIN_RESULT":
			emit_signal("sect_join_result", data)

		"SECT_LEAVE_RESULT":
			emit_signal("sect_leave_result", data)

		"DUNGEON_LIST":
			emit_signal("dungeon_list_received", data.get("dungeons", []))

		"COMBAT_LOG":
			emit_signal("combat_started", data)

		"SKILL_TREE_DATA":
			var trees = data.get("trees", [])
			var status = data.get("status", {})
			current_skill_state = status # Sync state
			emit_signal("skill_tree_data_received", trees, status)
		
		"SKILL_TREE_UNLOCK_RESULT":
			print(data)

		"SKILL_TREE_UPDATE":
			var status = data.get("status", {})
			# Merge update into current state (Shallow merge usually enough for dicts of dicts if structure aligns)
			# But deep merge might be safer. For now, assume keys in update replace keys in state.
			var dirty = false
			for k in status:
				if current_skill_state.has(k) and current_skill_state[k] == status[k]:
					continue
				current_skill_state[k] = status[k]
				dirty = true
			if dirty:
				emit_signal("skill_tree_update", current_skill_state)

		"SKILL_SLOT_ASSIGN_RESULT":
			emit_signal("skill_slot_assign_result", data)

		"CHAT_MESSAGE":
			emit_signal("chat_message_received", data.get("message", {}))

		"CHAT_HISTORY":
			emit_signal("chat_history_received", data.get("messages", []))

func _update_attributes(new_attrs: Dictionary):
	current_attributes = new_attrs
	emit_signal("attributes_updated", current_attributes)

func _update_progression(new_prog: Dictionary):
	current_progression = new_prog
	emit_signal("progression_updated", current_progression)

func _update_inventory(new_inv: Array):
	if current_inventory == new_inv:
		return
	current_inventory = new_inv
	emit_signal("inventory_updated", current_inventory)

func _update_equipment(new_eq: Dictionary):
	if current_equipment == new_eq:
		return
	current_equipment = new_eq
	emit_signal("equipment_updated", current_equipment)

# --- Command Helpers ---

func shop_buy(shop_id: String, slot_index: int, count: int = 1):
	NetworkManager.send_command("SHOP_BUY", {
		"shop_id": shop_id,
		"slot_index": slot_index,
		"count": count
	})

func auction_get_listings():
	NetworkManager.send_command("AUCTION_GET_LISTINGS")

func auction_list_item(item_id: String, count: int, price: int, is_bid: bool = false):
	NetworkManager.send_command("AUCTION_LIST", {
		"item_id": item_id,
		"count": count,
		"price": price,
		"is_bid": is_bid
	})

func auction_buy_now(listing_id: String):
	NetworkManager.send_command("AUCTION_BUY", {
		"listing_id": listing_id
	})

func auction_bid(listing_id: String, amount: int):
	NetworkManager.send_command("AUCTION_BID", {
		"listing_id": listing_id,
		"amount": amount
	})

func get_dungeons():
	NetworkManager.send_command("DUNGEON_GET_STAGES")

func start_dungeon(stage_id: String):
	NetworkManager.send_command("DUNGEON_START", {
		"stage_id": stage_id
	})

# Sect Helpers
func request_sect_info():
	NetworkManager.send_command("SECT_INFO")

func join_sect(sect_id: String):
	NetworkManager.send_command("SECT_JOIN", {"sect_id": sect_id})

func leave_sect():
	NetworkManager.send_command("SECT_LEAVE")

func request_shop_data(shop_id: String):
	NetworkManager.send_command("SHOP_GET", {"shop_id": shop_id})

# Skill Helpers
func request_skill_data():
	NetworkManager.send_command("SKILL_TREE_GET")

func unlock_skill_node(node_id: String):
	NetworkManager.send_command("SKILL_TREE_UNLOCK", {"node_id": node_id})

func assign_skill_slot(slot_idx: int, skill_id: String):
	NetworkManager.send_command("SKILL_SLOT_ASSIGN", {
		"slot_index": slot_idx,
		"skill_id": skill_id
	})

func _update_skill_state(new_state: Dictionary):
	var dirty = false
	# Merge into current_skill_state
	for k in new_state:
		if current_skill_state.has(k) and current_skill_state[k] == new_state[k]:
			continue
		current_skill_state[k] = new_state[k]
		dirty = true
	if dirty:
		emit_signal("skill_tree_update", current_skill_state)

func send_chat(channel: String, message: String, recipient_id = null):
	var payload = {
		"channel": channel,
		"message": message
	}
	if recipient_id:
		payload["recipient_id"] = recipient_id

	NetworkManager.send_command("SEND_CHAT", payload)

func query_chat_history():
	NetworkManager.send_command("CHAT_HISTORY")
