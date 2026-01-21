from dataclasses import dataclass, field
from typing import List, Dict, Optional, Set, Literal
from app.ecs.component import Component

# Constants for Types
DurationType = Literal["PERMANENT", "TURN_BASED", "TIME_BASED", "INSTANT"]
StackingRule = Literal["UNIQUE", "STACKABLE", "INDEPENDENT"]
EffectType = Literal["STAT_MOD", "DOT", "HOT", "CONTROL", "TRIGGER", "SHIELD", "SPECIAL"]
TriggerCondition = Literal["PASSIVE", "ON_TURN_START", "ON_HIT", "ON_STRUCK", "ON_DEATH"]
DispelType = Literal["HARD", "SOFT"]

@dataclass
class StatusEffect:
    """
    Represents an active status effect on an entity.

    Attributes:
        id (str): Unique identifier for the status effect instance.
        name (str): Display name of the effect.
        effect_type (EffectType): Type of effect.
        value (float): Magnitude of the effect (damage, heal, shield value, stat mod).
        duration (float): Remaining duration. Integer for turns, float for seconds.
        duration_type (DurationType): How the duration is handled.
        stacking_rule (StackingRule): How duplicates are handled.
        trigger_condition (TriggerCondition): When the effect triggers.
        dispel_type (DispelType): Whether the effect can be cleansed.

        source_id (Optional[str]): UID of the entity that applied the effect.
        stat_id (Optional[str]): The attribute ID modified by this effect (if applicable).

        stacks (int): Current stack count (for STACKABLE).
        max_stacks (int): Maximum stack count.

        # Shield specific
        shield_priority: int = 0
        shield_type: Literal["generic", "physical", "magic"] = "generic"
        max_shield_value: float = 0.0 # For UI or regeneration caps

        is_expired (bool): Flag indicating if the effect has expired.
    """
    id: str
    name: str
    effect_type: EffectType
    value: float = 0.0
    duration: float = 0.0
    duration_type: DurationType = "TURN_BASED"
    stacking_rule: StackingRule = "UNIQUE"
    trigger_condition: TriggerCondition = "PASSIVE"
    dispel_type: DispelType = "SOFT"
    modifier_type: Literal["FLAT", "PCT"] = "FLAT"

    source_id: Optional[str] = None
    stat_id: Optional[str] = None

    stacks: int = 1
    max_stacks: int = 1

    # Shield fields
    shield_priority: int = 0
    shield_type: Literal["generic", "physical", "magic"] = "generic"
    max_shield_value: float = 0.0

    is_expired: bool = False

@dataclass
class BattleStateComponent(Component):
    """
    Holds volatile combat state for an entity.

    Attributes:
        current_hp (float): Current hit points.
        max_hp (float): Maximum hit points.
        current_mp (float): Current mana points.
        max_mp (float): Maximum mana points.

        action_gauge (float): Accumulated action gauge for CTB turns.
        speed (float): Speed snapshot for CTB calculation.

        skill_cooldowns (Dict[str, float]): Map of skill_id -> remaining cooldown (seconds).

        status_effects (List[StatusEffect]): Active status effects (including shields).

        # Crowd control flags (Derived from status_effects)
        is_stunned: bool = False
        is_frozen: bool = False
        is_confused: bool = False
        is_silenced: bool = False
        is_disarmed: bool = False
        is_taunted: bool = False
        is_charmed: bool = False
        is_rooted: bool = False

        is_dead: bool = False
    """
    current_hp: float = 0.0
    max_hp: float = 0.0

    current_mp: float = 0.0
    max_mp: float = 0.0

    action_gauge: float = 0.0
    speed: float = 0.0

    skill_cooldowns: Dict[str, float] = field(default_factory=dict)

    status_effects: List[StatusEffect] = field(default_factory=list)

    # Crowd control flags
    is_stunned: bool = False
    is_frozen: bool = False
    is_confused: bool = False
    is_silenced: bool = False
    is_disarmed: bool = False
    is_taunted: bool = False
    is_charmed: bool = False
    is_rooted: bool = False

    is_dead: bool = False

    def get_shields(self) -> List[StatusEffect]:
        """Helper to get all active shields sorted by priority."""
        shields = [e for e in self.status_effects if e.effect_type == "SHIELD" and not e.is_expired]
        shields.sort(key=lambda x: x.shield_priority, reverse=True)
        return shields

@dataclass
class StrategyComponent(Component):
    """
    Defines AI behavior for an entity.
    """
    ai_type: str = "basic"
    target_priority: str = "lowest_hp"
    skills: List[str] = field(default_factory=list)
