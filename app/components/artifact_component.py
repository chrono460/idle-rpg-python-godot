from dataclasses import dataclass
from typing import Optional, Dict, Any
from app.ecs.component import Component

@dataclass
class ArtifactComponent(Component):
    """
    Defines the behavior of an artifact (companion).
    Now configures a skill to cast instead of raw effects.

    Attributes:
        owner_id (Optional[str]): UID of the owner entity.
        skill_id (str): The ID of the skill this artifact casts.
        trigger_type (str): The condition to trigger the artifact.
                            Values: "interval", "turn_start", "on_hit", "on_damage_taken".
        trigger_value (float): The threshold for the trigger.
                               - For "interval": seconds (or ticks).
                               - For "on_hit"/"on_damage_taken": chance (0.0 - 1.0).
        cooldown (float): Minimum time (seconds) between triggers.
        target_type (str): Strategy for targeting. e.g., "enemy_lowest_hp", "enemy_random", "self", "ally_lowest_hp".

        # Runtime state
        accumulated_time: float = 0.0
        last_trigger_time: float = 0.0
    """
    owner_id: Optional[str] = None
    skill_id: str = ""
    trigger_type: str = "interval"
    trigger_value: float = 5.0
    cooldown: float = 0.0
    target_type: str = "enemy_random"

    # Runtime state
    accumulated_time: float = 0.0
    last_trigger_time: float = 0.0

    def to_dict(self) -> Dict[str, Any]:
        return {
            #"owner_id": self.owner_id,
            "skill_id": self.skill_id,
            "trigger_type": self.trigger_type,
            "trigger_value": self.trigger_value,
            "cooldown": self.cooldown,
            "target_type": self.target_type
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'ArtifactComponent':
        return cls(
            #owner_id=data.get("owner_id"), # TODO: ref to entity_uid is not allowed to persist. Need better approach to save owner.
            skill_id=data.get("skill_id", ""),
            trigger_type=data.get("trigger_type", "interval"),
            trigger_value=data.get("trigger_value", 5.0),
            cooldown=data.get("cooldown", 0.0),
            target_type=data.get("target_type", "enemy_random")
        )
