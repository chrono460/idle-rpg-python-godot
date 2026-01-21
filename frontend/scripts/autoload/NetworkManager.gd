extends Node

signal connected
signal disconnected
signal reconnecting(attempt, max_attempts)
signal reconnect_failed
signal packet_received(type, data)
signal connection_error

var _socket: WebSocketPeer
var _url: String = ""
var _is_connected: bool = false
var _reconnect_timer: float = 0.0
var _reconnect_delay: float = 2.0
var _max_reconnect_attempts: int = 5
var _current_reconnect_attempts: int = 0
var _intentional_disconnect: bool = false
var _is_reconnecting: bool = false

func _ready():
	_socket = WebSocketPeer.new()
	set_process(false)

func connect_to_server(host: String, port: int, user_id: int):
	_intentional_disconnect = false
	_is_reconnecting = false
	_current_reconnect_attempts = 0
	_url = "ws://%s:%d/ws/%d" % [host, port, user_id]
	print("Connecting to: ", _url)

	var err = _socket.connect_to_url(_url)
	if err != OK:
		print("Unable to connect to server. Error code: ", err)
		emit_signal("connection_error")
		return

	set_process(true)

func disconnect_from_server():
	_intentional_disconnect = true
	_is_reconnecting = false
	_socket.close()
	_is_connected = false
	set_process(false)
	emit_signal("disconnected")

func _process(_delta):
	_socket.poll()
	var state = _socket.get_ready_state()

	if state == WebSocketPeer.STATE_OPEN:
		if not _is_connected:
			_on_connected()

		while _socket.get_available_packet_count():
			var packet = _socket.get_packet()
			var data_str = packet.get_string_from_utf8()
			if data_str:
				_handle_data(data_str)

	elif state == WebSocketPeer.STATE_CLOSED:
		if _is_connected:
			_on_disconnected()
		elif not _intentional_disconnect and not _is_reconnecting:
			if _url != "":
				_attempt_reconnect()

	elif state == WebSocketPeer.STATE_CLOSING:
		pass

func _on_connected():
	_is_connected = true
	_is_reconnecting = false
	_current_reconnect_attempts = 0
	print("Connected to server.")
	emit_signal("connected")

func _on_disconnected():
	_is_connected = false
	print("Disconnected from server.")
	emit_signal("disconnected")

	if not _intentional_disconnect:
		_attempt_reconnect()

func _attempt_reconnect():
	if _is_reconnecting: return

	if _current_reconnect_attempts >= _max_reconnect_attempts:
		print("Max reconnect attempts reached. Giving up.")
		_is_reconnecting = false
		emit_signal("reconnect_failed")
		# Optional: stop processing if we give up?
		# set_process(false)
		# But keeping it allows for maybe manual retry later?
		# For now, let's leave it running but without a trigger, unless intentional disconnect happens.
		return

	_is_reconnecting = true
	_current_reconnect_attempts += 1

	emit_signal("reconnecting", _current_reconnect_attempts, _max_reconnect_attempts)

	var delay = _reconnect_delay * pow(2, _current_reconnect_attempts - 1)
	if delay > 30.0: delay = 30.0

	print("Attempting to reconnect in %.1f seconds (Attempt %d/%d)..." % [delay, _current_reconnect_attempts, _max_reconnect_attempts])

	await get_tree().create_timer(delay).timeout

	print("Reconnecting now...")
	_is_reconnecting = false
	var err = _socket.connect_to_url(_url)

	if err != OK:
		print("Reconnect connection error: ", err)
		# _process will see CLOSED and call _attempt_reconnect again via the loop

func _handle_data(json_str: String):
	var json = JSON.new()
	var error = json.parse(json_str)
	if error == OK:
		var data = json.data
		if typeof(data) == TYPE_DICTIONARY and data.has("type"):
			# print("Packet received: ", data["type"])
			emit_signal("packet_received", data["type"], data)
		else:
			print("Received malformed JSON packet: ", data)
	else:
		print("JSON Parse Error: ", json.get_error_message(), " in ", json_str)

func send_command(type: String, payload: Dictionary = {}):
	if _socket.get_ready_state() != WebSocketPeer.STATE_OPEN:
		print("Cannot send command: Socket not open.")
		return

	var command = payload.duplicate()
	command["type"] = type

	var json_str = JSON.stringify(command)
	_socket.send_text(json_str)
