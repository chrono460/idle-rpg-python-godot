import logging
from typing import Dict, Any, List, Optional
from app.ecs.system import System
from app.components.narrative_component import DialogueStateComponent
from app.components.inventory_component import InventoryComponent
from app.components.attribute_component import AttributeComponent
from app.components.progression_component import ProgressionComponent
from app.models.config_models import GameConfig
from app.models.narrative_models import DialogueDefinition, DialogueTrigger

logger = logging.getLogger(__name__)

class NarrativeSystem(System):
    """
    Monitors game events and triggers dialogues.
    Also handles player choices in dialogues.
    """

    def __init__(self, config: GameConfig):
        self.config = config
        self.dialogue_map: Dict[str, DialogueDefinition] = {d.id: d for d in config.dialogues}

        # Index triggers for performance: type -> List[DialogueDefinition]
        self.triggers_map: Dict[str, List[DialogueDefinition]] = {}
        for d in config.dialogues:
            for trigger in d.triggers:
                if trigger.type not in self.triggers_map:
                    self.triggers_map[trigger.type] = []
                self.triggers_map[trigger.type].append(d)

    def initialize(self):
        """
        Subscribes to relevant events.
        """
        if hasattr(self.world, 'event_bus'):
            # Subscribe to all event types that appear in triggers
            for event_type in self.triggers_map.keys():
                self.world.event_bus.subscribe(event_type, self.create_event_handler(event_type))
        else:
            logger.error("World has no event_bus initialized!")

    def create_event_handler(self, event_type: str):
        """
        Factory to create a closure for event handling.
        """
        def handler(payload: Dict[str, Any]):
            self.on_event(event_type, payload)
        return handler

    def process(self, dt: float):
        pass

    def on_event(self, event_type: str, payload: Dict[str, Any]):
        """
        Generic event handler.
        """
        entity_uid = payload.get("entity_uid")
        if not entity_uid:
            return

        potential_dialogues = self.triggers_map.get(event_type, [])
        if not potential_dialogues:
            return

        # Sort by priority
        potential_dialogues.sort(key=lambda d: d.priority, reverse=True)

        for dialogue_def in potential_dialogues:
            if self._check_trigger(dialogue_def, event_type, payload):
                if self._try_trigger_dialogue(entity_uid, dialogue_def):
                    break # Only one dialogue per event?

    def _check_trigger(self, dialogue_def: DialogueDefinition, event_type: str, payload: Dict[str, Any]) -> bool:
        """
        Checks if the event payload matches the specific triggers of the dialogue.
        """
        matched = False
        for trigger in dialogue_def.triggers:
            if trigger.type == event_type:
                # Check value
                if trigger.type == "KILL_MONSTER":
                    monster_id = payload.get("monster_id")
                    if str(trigger.value) == str(monster_id):
                        matched = True
                        break
                elif trigger.type == "COLLECT_ITEM":
                    item_id = payload.get("item_id")
                    if str(trigger.value) == str(item_id):
                        matched = True
                        break
                elif trigger.type == "BREAKTHROUGH_SUCCESS":
                    new_stage = payload.get("new_stage")
                    if str(trigger.value) == str(new_stage):
                        matched = True
                        break
                elif trigger.type == "ENTER_STAGE":
                    stage_id = payload.get("stage_id")
                    if str(trigger.value) == str(stage_id):
                        matched = True
                        break

        return matched

    def _try_trigger_dialogue(self, entity_uid, dialogue_def: DialogueDefinition) -> bool:
        """
        Checks state and requirements, then triggers.
        """
        if not self.world.has_component(entity_uid, DialogueStateComponent):
            # Try to add it if missing (lazy init for old saves)
            self.world.add_component(entity_uid, DialogueStateComponent())

        state = self.world.get_component(entity_uid, DialogueStateComponent)

        if dialogue_def.one_time and dialogue_def.id in state.seen_dialogues:
            return False

        # Check requirements (e.g. level)
        if dialogue_def.requirements:
            # TODO: Implement requirement checks (Attribute check, etc.)
            pass

        # Trigger!
        state.seen_dialogues.add(dialogue_def.id)
        state.active_dialogue = dialogue_def.id

        logger.info(f"Triggering dialogue {dialogue_def.id} for {entity_uid}")

        self.world.event_bus.emit("DIALOGUE_EVENT", {
            "entity_uid": entity_uid,
            "dialogue_id": dialogue_def.id,
            "steps": [s.model_dump() for s in dialogue_def.steps]
        })

        return True

    def resolve_choice(self, entity_uid, dialogue_id: str, step_index: int, option_index: int) -> Dict[str, Any]:
        """
        Handles a player's choice in a dialogue.
        Applies rewards and task updates.
        Returns the result (next dialogue or close).
        """
        if dialogue_id not in self.dialogue_map:
            return {"success": False, "message": "Dialogue not found"}

        dialogue_def = self.dialogue_map[dialogue_id]

        # Validate step and option
        if step_index < 0 or step_index >= len(dialogue_def.steps):
             return {"success": False, "message": "Invalid step index"}

        step = dialogue_def.steps[step_index]
        if option_index < 0 or option_index >= len(step.options):
             return {"success": False, "message": "Invalid option index"}

        option = step.options[option_index]

        # 1. Apply Rewards
        rewards_granted = {}
        if option.rewards:
            # Items
            if option.rewards.items:
                inv = self.world.get_component(entity_uid, InventoryComponent)
                if inv:
                    for item_id, count in option.rewards.items.items():
                        inv.add_item({"id": item_id, "count": count})
                    rewards_granted["items"] = option.rewards.items

            # Currency (Gold)
            if option.rewards.gold > 0:
                 inv = self.world.get_component(entity_uid, InventoryComponent)
                 if inv:
                     inv.add_item("item_currency_gold", option.rewards.gold)
                     rewards_granted["gold"] = option.rewards.gold

            # EXP
            if option.rewards.exp > 0:
                prog = self.world.get_component(entity_uid, ProgressionComponent)
                if prog:
                    prog.current_exp += option.rewards.exp
                    rewards_granted["exp"] = option.rewards.exp

            # Attributes
            if option.rewards.attributes:
                attr = self.world.get_component(entity_uid, AttributeComponent)
                if attr:
                    for k, v in option.rewards.attributes.items():
                        # Modifiers? Base?
                        # Usually "Reward" implies permanent base stat increase or a permanent modifier.
                        # Let's add to base for simplicity in this context (consumables/rewards usually boost base).
                        if k in attr.base_values:
                            attr.base_values[k] += v
                        else:
                            attr.base_values[k] = v
                        attr._dirty = True
                    rewards_granted["attributes"] = option.rewards.attributes

        # 2. Handle Actions (Tasks)
        if option.actions:
            if option.actions.start_tasks:
                for task_id in option.actions.start_tasks:
                    if hasattr(self.world, 'event_bus'):
                        self.world.event_bus.emit("ASSIGN_TASK", {
                            "entity_uid": entity_uid,
                            "task_id": task_id
                        })

            # Emit choice event for tasks that listen to dialogue choices
            if hasattr(self.world, 'event_bus'):
                self.world.event_bus.emit("DIALOGUE_CHOICE", {
                    "entity_uid": entity_uid,
                    "dialogue_id": dialogue_id,
                    "option_text": option.text
                })

        # 3. Determine Result
        state = self.world.get_component(entity_uid, DialogueStateComponent)
        if option.next_dialogue_id:
             # Chain to next dialogue? Or next step?
             # "next_dialogue_id" usually implies a completely different dialogue definition or just a jump.
             # If it points to another dialogue ID in config:
             if option.next_dialogue_id in self.dialogue_map:
                 # Trigger the next one immediately?
                 # We can return it to client to handle, or trigger internal logic.
                 # Let's return it as "next_dialogue"
                 if state: state.active_dialogue = option.next_dialogue_id

                 # We need to fetch the definition of the NEXT dialogue to send to client
                 next_def = self.dialogue_map[option.next_dialogue_id]
                 return {
                     "success": True,
                     "action": "NEXT_DIALOGUE",
                     "dialogue_id": next_def.id,
                     "steps": [s.model_dump() for s in next_def.steps],
                     "rewards": rewards_granted
                 }
             elif option.next_dialogue_id == "CLOSE" or option.next_dialogue_id == "EXIT":
                  if state: state.active_dialogue = None
                  return {"success": True, "action": "CLOSE", "rewards": rewards_granted}
             else:
                  # Assume it's a "Step Jump" within client?
                  # Usually complex dialogues are split into IDs.
                  pass

        # Default: Close if no next link
        if state: state.active_dialogue = None
        return {"success": True, "action": "CLOSE", "rewards": rewards_granted}
