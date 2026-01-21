from typing import List, Optional, Union, Dict, Any
from pydantic import BaseModel, Field

class DialogueTrigger(BaseModel):
    """
    Defines a condition that triggers a dialogue.
    """
    type: str  # e.g., "KILL_MONSTER", "ENTER_STAGE", "LEVEL_UP", "ITEM_OBTAIN"
    value: Union[str, int, float] # The target ID or value (e.g. monster_id, stage_id, level)
    count: int = 1 # For future use (e.g. kill 10 monsters)

class DialogueReward(BaseModel):
    items: Dict[str, int] = Field(default_factory=dict, description="Item IDs and counts.")
    exp: float = Field(0.0, description="Experience points to grant.")
    attributes: Dict[str, float] = Field(default_factory=dict, description="Attribute bonuses (permanent).")
    gold: int = Field(0, description="Gold (currency).")

class DialogueAction(BaseModel):
    start_tasks: List[str] = Field(default_factory=list, description="List of task IDs to assign.")
    complete_tasks: List[str] = Field(default_factory=list, description="List of task IDs to force complete.")

class DialogueOption(BaseModel):
    """
    An option for the player to select in a dialogue.
    """
    text: str
    next_dialogue_id: Optional[str] = None # If None, ends dialogue or continues linearly
    rewards: Optional[DialogueReward] = None
    actions: Optional[DialogueAction] = None

class DialogueStep(BaseModel):
    """
    A single step in a dialogue sequence.
    """
    speaker_name: str
    text: str
    options: List[DialogueOption] = Field(default_factory=list)

class DialogueDefinition(BaseModel):
    """
    Defines a full dialogue event.
    """
    id: str
    triggers: List[DialogueTrigger]
    steps: List[DialogueStep]
    one_time: bool = True # If True, can only be seen once per player
    requirements: Optional[Dict[str, Any]] = None # e.g. {"level": 5}
    priority: int = 0 # Higher priority triggers first
