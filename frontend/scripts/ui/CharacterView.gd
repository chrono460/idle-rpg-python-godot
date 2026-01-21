extends Control

@onready var attr_container = $VBoxContainer/AttributeContainer/GridContainer
@onready var stage_label = $VBoxContainer/ProgressionContainer/StageLabel
@onready var sp_bar = $VBoxContainer/ProgressionContainer/SpBar
@onready var currency_container = $VBoxContainer/CurrencyContainer/GridContainer
@onready var req_label = $VBoxContainer/ProgressionContainer/BreakthroughContainer/ReqLabel
@onready var breakthrough_btn = $VBoxContainer/ProgressionContainer/BreakthroughContainer/BreakthroughBtn

var tween: Tween
var sp_label: Label

func _ready():
	# Setup Custom sp Label on top of the bar
	sp_label = Label.new()
	sp_label.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	sp_label.vertical_alignment = VERTICAL_ALIGNMENT_CENTER
	sp_label.set_anchors_preset(Control.PRESET_FULL_RECT)
	sp_bar.add_child(sp_label)
	
	# Disable built-in percentage if it exists (for standard ProgressBar)
	if "show_percentage" in sp_bar:
		sp_bar.show_percentage = false

	GameManager.attributes_updated.connect(_on_attributes_updated)
	GameManager.progression_updated.connect(_on_progression_updated)
	GameManager.inventory_updated.connect(_on_inventory_updated)

	breakthrough_btn.pressed.connect(_on_breakthrough_pressed)
	breakthrough_btn.disabled = true # Default disabled

	# Initial Render
	if not GameManager.current_attributes.is_empty():
		_on_attributes_updated(GameManager.current_attributes)
	if not GameManager.current_progression.is_empty():
		_on_progression_updated(GameManager.current_progression)
	if not GameManager.current_inventory.is_empty():
		_on_inventory_updated(GameManager.current_inventory)

func _on_attributes_updated(attrs: Dictionary):
	# Clear existing
	for child in attr_container.get_children():
		child.queue_free()

	# Populate new
	for key in attrs:
		var val = attrs[key]
		var label = Label.new()
		# Clean up key name "attr_str" -> "Str"
		var text = key.replace("attr_", "").capitalize()
		# Format float
		if val is float:
			val = "%.1f" % val
		label.text = "%s: %s" % [text, str(val)]
		attr_container.add_child(label)

func _on_progression_updated(prog: Dictionary):
	if prog.has("current_stage_id"):
		stage_label.text = "Stage: " + str(prog["current_stage_id"]).capitalize().replace("_", " ")

	# Update sp Bar Data
	var current_sp = prog.get("current_sp", 0.0)
	var max_sp = 0.0
	var req_text = ""
	var is_ready = true # Assume ready unless req fails

	if prog.has("requirements"):
		var reqs = prog["requirements"]
		if reqs.has("min_sp"):
			max_sp = float(reqs["min_sp"])

		# Build Req Text for Breakthrough (Resource costs, etc)
		var txts = []
		# Note: We display numeric sp req in the bar itself now, so maybe we only show items here?
		# Keeping logic similar to original but just showing resource costs in req_label if preferred
		
		# Original logic kept for req_label
		if max_sp > 0:
			if current_sp < max_sp:
				is_ready = false

		if reqs.has("resource_cost") and not reqs["resource_cost"].is_empty():
			for item_id in reqs["resource_cost"]:
				var count = reqs["resource_cost"][item_id]
				txts.append("%s x%d" % [item_id.replace("item_", ""), count])

		req_text = "Reqs: " + ", ".join(txts)

	req_label.text = req_text

	# Update Bar Visuals
	if max_sp > 0:
		sp_bar.max_value = max_sp
		
		# Calculate Percentage
		var pct = (current_sp / max_sp) * 100.0
		
		# Set Custom Text: "current / required (percentage .2f%)"
		# Example: 50 / 100 (50.00%)
		sp_label.text = "%d / %d (%.2f%%)" % [current_sp, max_sp, pct]
		
		# Animate Value (Tween)
		if tween:
			tween.kill()
		tween = create_tween()
		# Server ticks every 5s, so we tween over ~5s
		tween.tween_property(sp_bar, "value", current_sp, 1.0).set_trans(Tween.TRANS_LINEAR)
		
	else:
		if tween: tween.kill()
		sp_bar.value = 0
		sp_bar.max_value = 1
		sp_label.text = "MAX"

	breakthrough_btn.disabled = not is_ready
	# If no next stage, maybe hide button?
	if not prog.has("next_stage") or prog["next_stage"] == null:
		breakthrough_btn.text = "Max Stage"
		breakthrough_btn.disabled = true
	else:
		breakthrough_btn.text = "Breakthrough"

func _on_inventory_updated(items: Array):
	# Filter for currencies
	for child in currency_container.get_children():
		child.queue_free()

	for item in items:
		if str(item["id"]).begins_with("item_currency"):
			var label = Label.new()
			# "item_currency_gold" -> "Gold"
			var item_name = str(item["id"]).replace("item_currency_", "").capitalize()
			label.text = "%s: %d" % [item_name, item["count"]]
			currency_container.add_child(label)

func _on_breakthrough_pressed():
	# Send command
	NetworkManager.send_command("BREAKTHROUGH", {})
