extends Control

# Visualizer for Combat
# Handles parsing and displaying the CombatLog received from the backend.

@onready var log_text = $LogOutput
@onready var timer = $TurnTimer

var combat_log_queue = []
var is_playing = false

func _ready():
	# In a real game, we'd listen for COMBAT_LOG_RECEIVED from GameManager
	pass

func play_log(combat_log):
	log_text.text = "--- Battle Started ---\n"
	combat_log_queue = combat_log.get("events", []).duplicate()
	is_playing = true
	timer.start()

func _on_turn_timer_timeout():
	if not is_playing or combat_log_queue.is_empty():
		is_playing = false
		timer.stop()
		log_text.text += "--- Battle Ended ---\n"

		# Check for winner
		# Note: The combat_log dictionary usually has a 'winner_id' field at the top level
		# But here we are just iterating events. We can pass the whole log to access it if needed.
		return

	var event = combat_log_queue.pop_front()
	_visualize_event(event)

func _visualize_event(event):
	# Event types: "turn_start", "skill_cast", "damage", "heal", "buff_apply", "buff_expire", "death", "miss", "turn_end"
	var type = event.get("event_type", "unknown")
	var actor = _shorten_id(event.get("actor_id", "?"))
	var details = event.get("details", {})
	var msg = ""
	var target = "Target"

	match type:
		"turn_start":
			msg = "[Turn %s] %s starts turn (HP: %s)" % [str(event.get("turn_index", "?")), actor, str(int(details.get("hp", 0)))]
		"skill_cast":
			msg = " > %s casts %s" % [actor, details.get("skill_id", "Unknown Skill")]
		"damage":
			var dmg = int(details.get("final_damage", 0))
			var is_crit = details.get("is_crit", false)
			var crit_str = " (CRIT!)" if is_crit else ""
			target = _shorten_id(event.get("target_id") if event.has("target_id") else details.get("target_id", "Target"))
			# Note: CombatPayload details often have target_id.

			# If the event itself doesn't have target_id, check details.
			# In CombatSystem.py: details=result.model_dump(). result is CombatPayload which has target_id.

			if details.has("target_id"):
				target = _shorten_id(details["target_id"])

			var source_str = ""
			if details.get("source") == "artifact":
				source_str = " [Artifact]"

			# Handle "damage" field which is used by Artifact actions
			if dmg == 0 and details.has("damage"):
				dmg = int(details["damage"])

			msg = " > %s deals %s damage to %s%s%s" % [actor, str(dmg), target, crit_str, source_str]

		"miss":
			msg = " > %s attacks... MISS!" % actor
		"buff_apply":
			target = _shorten_id(event.get("target_id") if event.has("target_id") else details.get("target_id", "Target"))
			msg = " > %s gains effect: %s" % [target, details.get("message", "Buff")]
		"buff_expire":
			msg = " > %s effect expired: %s" % [actor, details.get("message", "Buff")]
		"death":
			msg = "!!! %s has DIED !!!" % actor
		"turn_end":
			if details.get("reason") == "stunned":
				msg = " > %s is STUNNED and skips turn." % actor
			else:
				# Usually we don't spam turn end unless special
				pass
		_:
			msg = "[%s] %s" % [actor, type]

	if msg != "":
		log_text.text += "[%s]" % event.get("timestamp") + msg + "\n"
		# Auto scroll
		var last_line = log_text.get_line_count() - 1
		log_text.scroll_vertical = last_line

func _shorten_id(full_id: String) -> String:
	# Show first 4 chars of UUID for readability, or use mapped name if we had it
	if full_id.length() > 8:
		return full_id.substr(0, 8)
	return full_id
