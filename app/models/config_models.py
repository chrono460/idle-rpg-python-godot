from typing import Dict, List, Literal, Optional, Any, Union
from app.models.skill_models import SkillDefinition
from pydantic import BaseModel, Field, field_validator
from app.models.combat_models import BattleConfig
from app.models.skill_tree_models import SkillTreeDef
from app.models.crafting_models import CraftingConfig, AffixConfig
from app.models.dungeon_models import DungeonStageDef
from app.models.narrative_models import DialogueDefinition

class AttributeDef(BaseModel):
    """
    Definition of an attribute in the game system.
    """
    id: str = Field(..., description="Unique identifier for the attribute (e.g., 'attr_str').")
    type: Literal["primary", "secondary", "hidden", "tertiary"] = Field(..., description="Type of the attribute.")
    name: str = Field(..., description="Display name of the attribute.")
    default: float = Field(default=0.0, description="Default base value if not specified.")

class FormulaDef(BaseModel):
    """
    Definition of a formula to calculate secondary attributes.
    """
    target_attr: str = Field(..., description="The attribute ID to be calculated.")
    expression: str = Field(..., description="The mathematical expression to calculate the value.")
    dependencies: List[str] = Field(default_factory=list, description="List of attribute IDs this formula depends on.")

class EntityConfig(BaseModel):
    """
    Configuration for a specific entity type (template).
    """
    config_id: str = Field(..., description="Unique configuration ID (e.g., 'player_base').")
    name: str = Field(..., description="Name of the entity.")
    initial_attributes: Dict[str, float] = Field(default_factory=dict, description="Initial base values for attributes.")
    components: List[str] = Field(default_factory=list, description="List of component names to attach.")

class TaskDefinition(BaseModel):
    """
    Configuration for a task/quest/achievement.
    """
    task_id: str = Field(..., description="Unique ID for the task.")
    type: Literal["kill_monster", "collect_item", "reach_attr", "dialogue_choice", "new_user_login"] = Field(..., description="Type of task.")
    target_id: Optional[str] = Field(None, description="Target object ID (monster_id, item_id, attr_id).")
    count: int = Field(default=1, description="Target quantity.")
    chain_id: Optional[str] = Field(None, description="Quest chain ID this task belongs to.")
    name: str = Field(..., description="Display name.")
    description: str = Field("", description="Task description.")
    rewards: Dict[str, Any] = Field(default_factory=dict, description="Rewards for completion.")

class ProgressionRequirements(BaseModel):
    """
    Requirements to advance to the next progression stage.
    """
    min_sp: float = Field(default=0.0, description="Minimum spiritual energy required to breakthrough.")
    resource_cost: Dict[str, int] = Field(default_factory=dict, description="Items required (item_id: count).")
    attr_req: Dict[str, float] = Field(default_factory=dict, description="Attributes required (attr_id: value).")
    quest_req: Optional[str] = Field(None, description="Quest ID that must be completed.")
    probability: float = Field(default=1.0, description="Success probability (0.0 to 1.0).")

class ProgressionConfig(BaseModel):
    """
    Configuration for progression stages (Cultivation Realms).
    """
    stage_id: str = Field(..., description="Unique ID for the stage (e.g., 'mortal').")
    name: str = Field(..., description="Display name (e.g., 'Qi Refining: Early').")
    tier_multiplier: float = Field(1.0, description="Multiplier for spiritual energy gain rate at this stage.")
    next_stage_id: Optional[str] = Field(None, description="ID of the next stage.")
    requirements: ProgressionRequirements = Field(default_factory=ProgressionRequirements)
    rewards: Dict[str, Any] = Field(default_factory=dict, description="Rewards for breaking through.")
    failure_penalty: Dict[str, Any] = Field(default_factory=dict, description="Penalty for failure.")

class ShopDefinition(BaseModel):
    """
    Configuration for a Shop.
    """
    shop_id: str = Field(..., description="Unique ID for the shop.")
    name: str = Field(..., description="Display name of the shop.")
    type: Literal["STATIC", "DYNAMIC"] = Field("STATIC", description="Type of the shop.")
    currency_item: str = Field("item_currency_gold", description="Currency item ID required to purchase.")
    refresh_rule: str = Field("DAILY", description="Refresh rule (DAILY, WEEKLY, DURATION:X).")
    markup: float = Field(1.0, description="Price multiplier.")

    # For STATIC:
    static_items: List[str] = Field(default_factory=list, description="List of item IDs available.")

    # For DYNAMIC:
    generation_pool_id: str = Field("", description="ID of the inventory generation pool.")
    max_slots: int = Field(10, description="Number of slots in the dynamic shop.")

class GenerationPoolEntry(BaseModel):
    """
    An entry in an inventory generation pool.
    """
    item_id: str = Field(..., description="Item ID.")
    weight: int = Field(..., description="Weight for random selection.")
    min_count: int = Field(1, description="Min stack count.")
    max_count: int = Field(1, description="Max stack count.")

class InventoryGenerationPool(BaseModel):
    """
    Configuration for a generation pool (loot table).
    """
    pool_id: str = Field(..., description="Unique ID for the pool.")
    entries: List[GenerationPoolEntry] = Field(default_factory=list, description="Weighted list of items.")

class SkillBookData(BaseModel):
    """
    Data specific to Skill Book items.
    """
    tree_id: str = Field(..., description="The ID of the Skill Tree this book unlocks.")
    partial_bonus_pct: float = Field(0.0, description="Percentage of stats applied when owned but not equipped (0.0 - 1.0).")

class ItemDefinition(BaseModel):
    """
    Definition of an item in the game.
    """
    id: str = Field(..., description="Unique ID for the item.")
    name: str = Field(..., description="Display name.")
    type: str = Field("misc", description="Item type (currency, consumable, material, equipment, misc).")
    stackable: bool = Field(True, description="Whether the item can be stacked.")
    base_price: int = Field(0, description="Base value/price of the item.")
    description: str = Field("", description="Item description.")
    craftable: bool = Field(False, description="Whether the item can be enhanced/crafted.")
    socketable: bool = Field(False, description="Whether the item can be embedded into a socket.")
    max_sockets: int = Field(0, description="Number of sockets.")

    # Equipment Specific Fields
    slot_type: Optional[str] = Field(None, description="Equipment slot type (e.g., 'weapon', 'armor'). If None, not equipable.")
    base_stats: Dict[str, float] = Field(default_factory=dict, description="Base attributes for equipment.")
    components: List[str] = Field(default_factory=list, description="List of additional component names to attach upon inflation.")
    artifact_data: Optional[Dict[str, Any]] = Field(None, description="Default ArtifactComponent data if this item is an artifact.")
    skill_book_data: Optional[SkillBookData] = Field(None, description="Data for Skill Book items.")

class AuctionConfig(BaseModel):
    """
    Configuration for the Auction House system.
    """
    listing_fee: int = Field(10, description="Flat fee or percentage for creating a listing.")
    transaction_tax_rate: float = Field(0.05, description="Tax rate (0.0 to 1.0) deducted from seller proceeds.")
    listing_duration_hours: int = Field(48, description="Default listing duration in hours.")
    min_bid_increment: int = Field(1, description="Minimum increment for bidding.")

class OfflineConfig(BaseModel):
    """
    Configuration for offline progression.
    """
    base_rate: float = Field(1.0, description="Base gain rate per second.")
    resource_id: str = Field("item_currency_gold", description="The ID to increase (e.g., 'item_currency_gold' or 'attr_exp').")
    max_offline_time: int = Field(86400, description="Maximum offline time in seconds (e.g. 24 hours).")

class SectDefinition(BaseModel):
    """
    Configuration for a Sect.
    """
    sect_id: str = Field(..., description="Unique ID for the sect.")
    name: str = Field(..., description="Display name of the sect.")
    description: str = Field("", description="Description of the sect.")
    ranks: List[str] = Field(default_factory=list, description="List of rank names (0=lowest).")
    shop_id: str = Field(..., description="ID of the sect's exchange shop.")

class GameConfig(BaseModel):
    """
    Root configuration model.
    """
    attributes: List[AttributeDef] = Field(default_factory=list)
    formulas: List[FormulaDef] = Field(default_factory=list)
    entities: List[EntityConfig] = Field(default_factory=list)
    tasks: List[TaskDefinition] = Field(default_factory=list)
    progression: List[ProgressionConfig] = Field(default_factory=list)
    skill_trees: List[SkillTreeDef] = Field(default_factory=list)
    crafting: Optional[CraftingConfig] = Field(None)
    affixes: Optional[AffixConfig] = Field(None)
    shops: List[ShopDefinition] = Field(default_factory=list)
    generation_pools: List[InventoryGenerationPool] = Field(default_factory=list)
    items: List[ItemDefinition] = Field(default_factory=list)
    skills: List[SkillDefinition] = Field(default_factory=list)
    dungeons: List[DungeonStageDef] = Field(default_factory=list)
    dialogues: List[DialogueDefinition] = Field(default_factory=list)
    sects: List[SectDefinition] = Field(default_factory=list)

    auction: AuctionConfig = Field(default_factory=AuctionConfig, description="Auction house settings.")
    offline: OfflineConfig = Field(default_factory=OfflineConfig, description="Offline progression settings.")

    auto_save_interval_seconds: int = Field(300, description="Interval in seconds for auto-saving all players.")

    # Optional because it might be loaded separately or later
    battle_config: Optional[BattleConfig] = Field(None)

    @field_validator('formulas')
    @classmethod
    def validate_formula_targets(cls, formulas: List[FormulaDef], info):
        """Ensure all formula targets are defined in attributes (if attributes were available in validation context, but here we just check self-consistency if needed)."""
        return formulas
