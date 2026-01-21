extends Control

@onready var messages_container = $VBoxContainer/ScrollContainer/MessagesList
@onready var input_field = $VBoxContainer/HBoxContainer/InputField
@onready var channel_selector = $VBoxContainer/HBoxContainer/ChannelOption
@onready var send_button = $VBoxContainer/HBoxContainer/SendButton

var channels = ["GLOBAL", "SECT", "DM", "BATTLE", "SYSTEM"]
var selected_channel = "GLOBAL"

func _ready():
	# Setup Channel Selector
	channel_selector.clear()
	for ch in channels:
		channel_selector.add_item(ch)
	channel_selector.selected = 0
	channel_selector.item_selected.connect(_on_channel_selected)

	# Setup Input
	send_button.pressed.connect(_on_send_pressed)
	input_field.text_submitted.connect(_on_text_submitted)

	# Connect to GameManager
	GameManager.chat_message_received.connect(_on_message_received)
	GameManager.chat_history_received.connect(_on_history_received)
	
	# Manually query chat history
	GameManager.query_chat_history()

func _on_channel_selected(index):
	selected_channel = channels[index]
	# If DM, maybe prompt for user ID? Or use a specific command syntax?
	# For now, simplistic UI: if DM is selected, user must type "/dm <user_id> <msg>"
	# or we add a "Target" input field.
	# To keep UI simple in this iteration, I'll rely on the input field parsing
	# OR just expect the user to type /dm in GLOBAL channel if they want to DM.
	# But wait, backend expects specific ChatChannel enum in payload.
	# If user selects DM in dropdown, we need a target.
	# Let's add a placeholder text change.
	if selected_channel == "DM":
		input_field.placeholder_text = "TargetID Message..."
	else:
		input_field.placeholder_text = "Type a message..."

func _on_send_pressed():
	_submit_message()

func _on_text_submitted(text):
	_submit_message()

func _submit_message():
	var text = input_field.text.strip_edges()
	if text.is_empty():
		return

	var recipient_id = null
	var final_channel = selected_channel

	# Simple parsing for DM if selected in dropdown
	if selected_channel == "DM":
		var parts = text.split(" ", true, 1)
		if parts.size() < 2:
			_add_system_message("Usage: <TargetID> <Message>")
			return
		recipient_id = parts[0]
		text = parts[1]

	# Also support slash commands override
	if text.begins_with("/dm "):
		final_channel = "DM"
		var parts = text.substr(4).split(" ", true, 1)
		if parts.size() < 2:
			_add_system_message("Usage: /dm <TargetID> <Message>")
			return
		recipient_id = parts[0]
		text = parts[1]
	elif text.begins_with("/g "):
		final_channel = "GLOBAL"
		text = text.substr(3)
	elif text.begins_with("/s "):
		final_channel = "SECT"
		text = text.substr(3)

	GameManager.send_chat(final_channel, text, recipient_id)
	input_field.text = ""

func _on_message_received(msg: Dictionary):
	_add_message_node(msg)

func _on_history_received(msgs: Array):
	# Clear existing?
	for child in messages_container.get_children():
		child.queue_free()

	for msg in msgs:
		_add_message_node(msg)

func _add_message_node(msg: Dictionary):
	var label = RichTextLabel.new()
	label.fit_content = true
	label.bbcode_enabled = true
	label.text = _format_message(msg)
	messages_container.add_child(label)
	# Auto scroll
	await get_tree().process_frame
	$VBoxContainer/ScrollContainer.scroll_vertical = $VBoxContainer/ScrollContainer.get_v_scroll_bar().max_value

func _format_message(msg: Dictionary) -> String:
	var color = "white"
	var prefix = ""
	match msg.channel:
		"GLOBAL":
			color = "#cccccc"
			prefix = "[G]"
		"SECT":
			color = "#00ff00"
			prefix = "[Sect]"
		"DM":
			color = "#ff00ff"
			prefix = "[DM]"
		"SYSTEM":
			color = "#ffff00"
			prefix = "[SYS]"
		"BATTLE":
			color = "#ff0000"
			prefix = "[Bat]"

	var sender = msg.get("sender_name", "Unknown")
	var text = msg.get("message", "")
	return "[color={color}]{prefix} {sender}: {text}[/color]".format({"color": color, "prefix": prefix, "sender": sender, "text": text})

func _add_system_message(text: String):
	var msg = {"channel": "SYSTEM", "sender_name": "Client", "message": text}
	_add_message_node(msg)
