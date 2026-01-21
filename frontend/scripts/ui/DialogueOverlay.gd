extends Control

@onready var panel = $Panel
@onready var speaker_label = $Panel/VBoxContainer/SpeakerName
@onready var text_label = $Panel/VBoxContainer/DialogueText
@onready var options_container = $Panel/VBoxContainer/OptionsContainer
@onready var bottom_nav = $"../BottomNav"

var current_dialogue_id: String = ""
var current_steps: Array = []
var current_step_index: int = 0

func _ready():
	visible = false
	NetworkManager.packet_received.connect(_on_network_message)

func _on_network_message(type: String, payload: Dictionary):
	if type == "DIALOGUE_EVENT":
		_start_dialogue(payload)
	elif type == "DIALOGUE_CHOICE_RESULT":
		_handle_choice_result(payload)

func _start_dialogue(payload: Dictionary):
	current_dialogue_id = payload.get("dialogue_id", "")
	current_steps = payload.get("steps", [])
	current_step_index = 0

	if current_steps.size() > 0:
		_show_step(0)
		visible = true
		bottom_nav.visible = false

func _show_step(index: int):
	if index >= current_steps.size():
		return

	var step = current_steps[index]
	speaker_label.text = step.get("speaker_name", "Unknown")
	text_label.text = step.get("text", "")

	# Clear old options
	for child in options_container.get_children():
		child.queue_free()

	# Create new options
	var options = step.get("options", [])
	if options.size() == 0:
		# Add default "Continue" or "Close" if no options?
		# Spec says options list in definition. If empty, usually just "Close" or implicit click.
		# Let's add a "Close" button if truly empty.
		var btn = Button.new()
		btn.text = "Close"
		btn.pressed.connect(func(): _close_dialogue())
		options_container.add_child(btn)
	else:
		for i in range(options.size()):
			var opt = options[i]
			var btn = Button.new()
			btn.text = opt.get("text", "Option")
			btn.pressed.connect(func(): _select_option(i))
			options_container.add_child(btn)

func _select_option(option_index: int):
	# Send choice to backend
	NetworkManager.send_command("DIALOGUE_CHOICE", {
		"dialogue_id": current_dialogue_id,
		"step_index": current_step_index,
		"option_index": option_index
	})

func _handle_choice_result(payload: Dictionary):
	if not payload.get("success", false):
		print("Dialogue Error: ", payload.get("message"))
		return

	var action = payload.get("action", "CLOSE")

	if action == "NEXT_DIALOGUE":
		# Start new dialogue
		current_dialogue_id = payload.get("dialogue_id")
		current_steps = payload.get("steps", [])
		current_step_index = 0
		_show_step(0)
	elif action == "CLOSE":
		_close_dialogue()
	elif action == "NEXT_STEP":
		# Handle multi-step dialogue within same ID (not yet implemented in backend but prepared here)
		current_step_index += 1
		if current_step_index < current_steps.size():
			_show_step(current_step_index)
		else:
			_close_dialogue()

func _close_dialogue():
	visible = false
	current_dialogue_id = ""
	current_steps = []
	bottom_nav.visible = true
