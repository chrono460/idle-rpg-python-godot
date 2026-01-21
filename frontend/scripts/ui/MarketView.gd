extends Control

@onready var tab_container = $TabContainer
@onready var shop_item_list = $TabContainer/Shop/ItemList
@onready var auction_list = $TabContainer/Auction/VBoxContainer/AuctionList
@onready var bid_input = $TabContainer/Auction/VBoxContainer/HBoxContainer/BidAmount
@onready var refresh_shop_btn # = $TabContainer/Shop/RefreshBtn

var current_shop_id = "shop_general" # Default shop
var current_shop_items = []

func _ready():
	visibility_changed.connect(_on_visibility_changed)

	GameManager.listing_result.connect(_on_listing_result)
	GameManager.buy_result.connect(_on_buy_result)
	GameManager.auction_listings_received.connect(_on_auction_listings)

	GameManager.shop_data_received.connect(_on_shop_data_received)
	GameManager.shop_buy_result.connect(_on_shop_buy_result)

	# Initial fetch
	if visible:
		_refresh_shop()
		_refresh_auctions()

func _on_visibility_changed():
	if visible:
		_refresh_shop()
		_refresh_auctions()

func _refresh_shop():
	GameManager.request_shop_data(current_shop_id)

func _refresh_auctions():
	GameManager.auction_get_listings()

func _on_shop_data_received(data):
	if data["shop_id"] == current_shop_id:
		_update_shop_list(data["items"])

func _update_shop_list(items):
	shop_item_list.clear()
	current_shop_items = items
	for item in items:
		# Format: "ItemName (xCount) - Price: X"
		var text = "%s (x%d) - Price: %d" % [item.get("id", "?"), item.get("count", 1), item.get("price", 0)]
		shop_item_list.add_item(text)

func _on_shop_buy_pressed():
	var selected = shop_item_list.get_selected_items()
	if selected.size() > 0:
		var idx = selected[0]
		# Ensure mapping to slot_index
		if idx < current_shop_items.size():
			var item_data = current_shop_items[idx]
			var slot_index = item_data.get("slot_index", idx)
			GameManager.shop_buy(current_shop_id, slot_index, 1)

func _on_shop_buy_result(result):
	if result["success"]:
		_refresh_shop() # Refresh inventory on successful buy
	else:
		print("Shop Buy Failed: ", result.get("message", "Unknown"))

func _on_auction_listings(listings):
	auction_list.clear()
	for item in listings:
		# Format: "ItemName (xCount) - Price: X - Time: Yh"
		var text = "%s (x%d) - Price: %d" % [item.get("item_id", "?"), item.get("count", 1), item.get("price", 0)]
		if item.get("is_bid", false):
			text += " [Bidding]"

		# Store listing ID as metadata (if Godot ItemList supports it, or parallel array)
		var idx = auction_list.add_item(text)
		auction_list.set_item_metadata(idx, item["listing_id"])

func _on_bid_pressed():
	var selected = auction_list.get_selected_items()
	if selected.size() > 0:
		var idx = selected[0]
		var listing_id = auction_list.get_item_metadata(idx)
		var amount = int(bid_input.text)
		GameManager.auction_bid(listing_id, amount)

func _on_buy_now_pressed():
	var selected = auction_list.get_selected_items()
	if selected.size() > 0:
		var idx = selected[0]
		var listing_id = auction_list.get_item_metadata(idx)
		GameManager.auction_buy_now(listing_id)

func _on_listing_result(result):
	print("Listing Result: ", result)
	_refresh_auctions()

func _on_buy_result(result):
	print("Buy Result: ", result)
	_refresh_auctions()
