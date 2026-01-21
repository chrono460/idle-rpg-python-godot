from typing import Dict, Optional, Literal, List
from pydantic import BaseModel, Field

class SkillDefinition(BaseModel):
    """
    Definition of an active skill in combat.
    """
    id: str = Field(..., description="Unique ID of the skill.")
    name: str = Field(..., description="Display name.")
    description: str = Field("", description="Skill description.")
    skill_type: Literal["DAMAGE", "HEAL", "BUFF"] = Field("DAMAGE", description="Type of skill.")

    # Combat Stats
    damage_multiplier: float = Field(1.0, description="Multiplier for Atk stats.")
    flat_bonus: float = Field(0.0, description="Flat damage bonus.")
    damage_type: str = Field("physical", description="Type of damage (physical, magic, fire, etc).")

    # Targeting
    target_type: Literal["single", "aoe", "self", "ally"] = Field("single", description="Targeting logic.")

    # Costs & Cooldowns
    cost: Dict[str, int] = Field(default_factory=dict, description="Resource cost (e.g. {'attr_mp_cur': 10}).")
    cooldown: float = Field(0.0, description="Cooldown in turns or seconds.")

    # Effects (Optional integration with StatusEffectSystem)
    apply_status: List[str] = Field(default_factory=list, description="List of StatusEffect IDs to apply on hit.")
