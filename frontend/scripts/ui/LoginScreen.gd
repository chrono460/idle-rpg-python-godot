extends Control

# Login Screen with UX Improvements
# - Auto-focus on input
# - Enter key support
# - Loading states
# - Error feedback

@onready var user_id_input = $VBoxContainer/UserIDInput
@onready var connect_button = $VBoxContainer/ConnectButton
@onready var status_label = $VBoxContainer/StatusLabel

func _ready():
	# UX: Focus input immediately so user can type
	if user_id_input:
		user_id_input.grab_focus()
		# UX: Allow pressing Enter to submit
		user_id_input.text_submitted.connect(_on_text_submitted)

	# Listen for network events to handle UI states
	NetworkManager.connected.connect(_on_connected_success)
	NetworkManager.reconnect_failed.connect(_on_connection_failed)
	NetworkManager.connection_error.connect(_on_connection_failed)
	NetworkManager.reconnecting.connect(_on_reconnecting)

	# Check if already connected (e.g. fast reload)
	if NetworkManager._is_connected:
		_switch_to_dashboard()

func _on_text_submitted(_new_text):
	_on_connect_button_pressed()

func _on_connect_button_pressed():
	var uid_str = "1" # Default
	if user_id_input and user_id_input.text:
		uid_str = user_id_input.text

	if uid_str.is_valid_int():
		var uid = uid_str.to_int()
		status_label.text = "Connecting..."

		# UX: Disable controls to prevent double-submit and show processing state
		_set_loading(true)

		GameManager.login(uid)
	else:
		status_label.text = "Invalid User ID"
		status_label.modulate = Color(1, 0.4, 0.4) # Reddish error hint
		# Reset modulate after a while? For now, just red is fine.

func _set_loading(is_loading: bool):
	connect_button.disabled = is_loading
	if user_id_input:
		user_id_input.editable = not is_loading

	if is_loading:
		connect_button.text = "Connecting..."
	else:
		connect_button.text = "Connect"

func _on_connected_success():
	_switch_to_dashboard()

func _on_reconnecting(attempt, max_attempts):
	status_label.text = "Connecting... (%d/%d)" % [attempt, max_attempts]
	status_label.modulate = Color(1, 1, 1) # Reset color

func _on_connection_failed():
	status_label.text = "Connection Failed. Try again."
	status_label.modulate = Color(1, 0.4, 0.4)
	_set_loading(false)

	# UX: Refocus input for retry
	if user_id_input:
		user_id_input.grab_focus()

func _switch_to_dashboard():
	get_tree().change_scene_to_file("res://scenes/MainGame.tscn")
