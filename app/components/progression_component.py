from typing import Dict
from dataclasses import dataclass, field
import time
from app.ecs.component import Component

@dataclass
class ProgressionComponent(Component):
    """
    Tracks the progression/cultivation state of an entity.

    Attributes:
        current_stage_id (str): The ID of the current cultivation stage.
        current_sp (float): The current accumulated spiritual energy points.
        last_tick (float): Timestamp of the last spiritual energy gain calculation.
        active (bool): Whether the component is active (used for initialization).
        active_modifiers (Dict[str, float]): Cache of currently active passive modifiers from skill trees (attr_id -> total_bonus).
    """
    current_stage_id: str = "mortal"
    current_sp: float = 0.0
    last_tick: float = 0.0
    active: bool = True
    
    # Cache of currently active passive modifiers from skill trees
    # attr_id -> total_bonus
    active_modifiers: Dict[str, float] = field(default_factory=dict)

    def __post_init__(self):
        """
        Runs after the generated __init__ method.
        Handles the logic to default last_tick to current time if 0.0.
        """
        if self.last_tick == 0.0:
            self.last_tick = time.time()

    def to_dict(self) -> dict:
        """
        Serializes the component to a dictionary.

        Returns:
            dict: The serialized component data.
        """
        return {
            "current_stage_id": self.current_stage_id,
            "current_sp": self.current_sp,
            "last_tick": self.last_tick,
            "active_modifiers": self.active_modifiers
        }

    @classmethod
    def from_dict(cls, data: dict) -> 'ProgressionComponent':
        """
        Deserializes a dictionary to a ProgressionComponent.

        Args:
            data (dict): The dictionary containing component data.

        Returns:
            ProgressionComponent: The initialized component.
        """
        return cls(
            current_stage_id=data.get("current_stage_id", "mortal"),
            current_sp=data.get("current_sp", 0.0),
            last_tick=data.get("last_tick", 0.0),
            active_modifiers=data.get("active_modifiers", {}),
            active=False
        )