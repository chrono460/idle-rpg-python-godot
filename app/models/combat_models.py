from typing import Dict, List, Literal, Optional, Any
from pydantic import BaseModel, Field

# --- Configuration Models ---

class BattleConfig(BaseModel):
    """
    Configuration for combat formulas and constants.
    """
    base_hit_rate: float = Field(0.9, description="Base hit rate (e.g., 0.9 for 90%).")
    base_crit_rate: float = Field(0.05, description="Base crit rate.")
    base_crit_damage_multiplier: float = Field(1.5, description="Damage multiplier on critical hit.")

    # Formulas are Python-like expressions.
    # Variables available: attacker, target (AttributeComponent access via .get_value())
    # e.g. "attacker.attr_atk - target.attr_def"

    damage_formula: str = Field(
        "attacker.attr_atk",
        description="Formula for raw damage before mitigation."
    )
    healing_formula: str = Field(
        "attacker.attr_atk_mag", # Default to Magic Attack
        description="Formula for base healing amount."
    )
    defense_formula: str = Field(
        "damage * (1 - (defense / (defense + K)))",
        description="Formula for damage mitigation."
    )
    mitigation_k_formula: str = Field(
        "100",
        description="Formula for the mitigation constant K (can depend on level)."
    )
    hit_chance_formula: str = Field(
        "base_hit_rate + (attacker.attr_hit - target.attr_eva) * 0.01",
        description="Formula for hit chance."
    )
    crit_chance_formula: str = Field(
        "base_crit_rate + (attacker.attr_crit - target.attr_crit_res) * 0.01 + (attacker.attr_luc * 0.0005)",
        description="Formula for critical hit chance."
    )

    # Elemental Matrix
    # Outer Key: Attacker Element (e.g., "fire")
    # Inner Key: Defender Element (e.g., "water")
    # Value: Multiplier (e.g., 0.8 for Fire vs Water)
    elemental_matrix: Dict[str, Dict[str, float]] = Field(
        default_factory=dict,
        description="Matrix for elemental damage multipliers."
    )


# --- Runtime Models ---

class CombatEvent(BaseModel):
    """
    Represents a single discrete event in the combat log.
    """
    turn_index: int
    actor_id: str
    event_type: Literal["turn_start", "skill_cast", "damage", "heal", "buff_apply", "buff_expire", "death", "miss", "turn_end", "trigger_log"]
    timestamp: float
    details: Dict[str, Any] = Field(default_factory=dict)

class CombatLog(BaseModel):
    """
    Complete log of a battle.
    """
    battle_id: str
    seed: Any # Can be int, str, etc.
    participants: List[str] # Entity IDs
    winner_id: Optional[str] = None
    events: List[CombatEvent] = Field(default_factory=list)

class CombatPayload(BaseModel):
    """
    Data passed through the combat pipeline.
    """
    attacker_id: str = Field(..., description="Entity ID of the attacker.")
    target_id: str = Field(..., description="Entity ID of the target.")
    skill_id: Optional[str] = Field(None, description="Optional skill ID used.")
    seed: Any = Field(..., description="RNG seed for deterministic resolution.")

    damage_type: str = Field("physical", description="Type of damage (e.g., physical, fire, water).")
    skill_type: Literal["DAMAGE", "HEAL", "BUFF"] = Field("DAMAGE", description="Type of skill.")

    # Skill Modifiers (Inputs)
    skill_multiplier: float = Field(1.0, description="Damage multiplier from skill (e.g., 1.5 for 150%).")
    skill_flat_bonus: float = Field(0.0, description="Flat damage bonus from skill.")

    # Special Mechanics (Inputs)
    true_damage_amount: float = Field(0.0, description="Amount of true damage (bypasses defense).")
    execute_threshold: float = Field(0.0, description="HP percentage threshold for execution (e.g., 0.2 for 20%).")

    # Pipeline interim state
    is_hit: bool = Field(False, description="Whether the attack hit.")
    is_crit: bool = Field(False, description="Whether the attack was a critical hit.")
    raw_damage: float = Field(0.0, description="Raw damage calculated before mitigation.")
    mitigated_damage: float = Field(0.0, description="Damage after defense mitigation.")
    final_damage: float = Field(0.0, description="Final damage applied to HP.")
    absorbed_by_shield: float = Field(0.0, description="Amount of damage absorbed by shields.")

    # Post-Calculation Effects
    lifesteal_amount: float = Field(0.0, description="Amount of HP stolen by attacker.")
    reflect_amount: float = Field(0.0, description="Amount of damage reflected to attacker.")
    heal_amount: float = Field(0.0, description="Amount of HP restored to target (if HEAL skill).")

    # Tags
    tags: List[str] = Field(default_factory=list, description="List of event tags (e.g., 'CRIT', 'MISS', 'KILL').")

    def reset(self):
        """Resets the payload for pooling reuse."""
        self.is_hit = False
        self.is_crit = False
        self.raw_damage = 0.0
        self.mitigated_damage = 0.0
        self.final_damage = 0.0
        self.absorbed_by_shield = 0.0
        self.lifesteal_amount = 0.0
        self.reflect_amount = 0.0
        self.heal_amount = 0.0
        self.tags.clear()
        self.damage_type = "physical"
        self.skill_type = "DAMAGE"
        self.skill_multiplier = 1.0
        self.skill_flat_bonus = 0.0
        self.true_damage_amount = 0.0
        self.execute_threshold = 0.0
