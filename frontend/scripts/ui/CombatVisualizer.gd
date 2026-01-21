extends Node

# Combat Visualizer Logic
# Parses COMBAT_LOG and queues animations.

var log_queue: Array = []
var is_playing: bool = false

# Emits signals for the View to update UI, or handles it directly if given reference.
# For now, we update the logic to match the correct protocol (Events instead of Turns).

func parse_combat_log(combat_log: Dictionary):
	# Corrected: Expect 'events', not 'turns'
	if not combat_log.has("events"):
		return

	log_queue = combat_log["events"].duplicate()
	is_playing = true
	_play_next_event()

func _play_next_event():
	if log_queue.is_empty():
		is_playing = false
		return

	var event = log_queue.pop_front()
	_visualize_event(event)

	# Simulate delay - in a real Node, we'd use a Timer or await
	# await get_tree().create_timer(0.5).timeout
	# _play_next_event()

func _visualize_event(event):
	var type = event.get("event_type", "unknown")
	var actor = event.get("actor_id", "?")
	var details = event.get("details", {})

	# Logic mirror of CombatView.gd
	# This script can be used if we want to decouple logic from the Control node later.
	print("Visualizing Event: ", type, " Actor: ", actor, " Details: ", details)
