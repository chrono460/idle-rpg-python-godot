from typing import List, Dict, Optional, Literal
from enum import Enum
from pydantic import BaseModel, Field

class SkillNodeType(str, Enum):
    PASSIVE = "passive"       # Stat bonus
    ACTIVE = "active"         # Unlocks a combat skill
    MECHANIC = "mechanic"     # Modifies game rules
    BRANCH = "branch"         # Structural node, often mutually exclusive

class SkillNodeUnlockType(str, Enum):
    RESOURCE = "resource"         # Pay gold/items
    PROFICIENCY = "proficiency"   # Use skill X times
    TIME = "time"                 # Wait X seconds
    CHALLENGE = "challenge"       # Complete task

class SkillNodeDef(BaseModel):
    id: str = Field(..., description="Unique ID of the node within the tree (or globally).")
    name: str = Field(..., description="Display name.")
    description: str = Field("", description="Description of effects.")
    type: SkillNodeType = Field(..., description="Type of the node.")

    # Structure
    parent_ids: List[str] = Field(default_factory=list, description="IDs of prerequisite nodes.")
    mutually_exclusive_group: Optional[str] = Field(None, description="If set, only one node in this group can be unlocked.")

    # Progression
    max_level: int = Field(default=1, description="Maximum level of this node.")

    # Requirements / Costs (Can have multiple)
    cost: Dict[str, int] = Field(default_factory=dict, description="Resource cost per level (item_id: amount).")
    time_gate_seconds: int = Field(default=0, description="Time in seconds required to unlock/upgrade.")
    proficiency_req: Optional[Dict[str, int]] = Field(None, description="Proficiency required (skill_id: count).")
    task_req: Optional[str] = Field(None, description="Task ID required to unlock.")

    # Effects
    attributes: Dict[str, float] = Field(default_factory=dict, description="Attribute bonuses (for PASSIVE).")
    unlock_skill_id: Optional[str] = Field(None, description="Skill ID to unlock (for ACTIVE).")
    mechanic_id: Optional[str] = Field(None, description="Mechanic ID to enable (for MECHANIC).")

class SkillTreeDef(BaseModel):
    id: str = Field(..., description="Unique ID for the skill tree.")
    name: str = Field(..., description="Display name of the tree.")
    nodes: List[SkillNodeDef] = Field(default_factory=list, description="List of nodes in this tree.")
