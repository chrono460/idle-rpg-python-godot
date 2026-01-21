from typing import List, Dict, Optional, Any
from pydantic import BaseModel, Field

class DungeonReward(BaseModel):
    """
    Definition of rewards for clearing a dungeon stage.
    """
    items: Dict[str, int] = Field(default_factory=dict, description="Items awarded (item_id: count).")
    exp: int = Field(0, description="Experience points awarded.")
    gold: int = Field(0, description="Gold awarded.")

class DungeonStageDef(BaseModel):
    """
    Definition of a dungeon stage.
    """
    id: str = Field(..., description="Unique ID for the stage (e.g., 'stage_1_1').")
    name: str = Field(..., description="Display name of the stage.")
    description: str = Field("", description="Description of the stage.")
    recommended_level: int = Field(1, description="Recommended player level.")
    stamina_cost: int = Field(0, description="Stamina cost to enter.")

    # Enemies
    boss_entity_id: str = Field(..., description="The config ID of the boss/enemy entity.")

    # Rewards
    first_clear_rewards: Optional[DungeonReward] = Field(None, description="Rewards for the first clear.")
    repeat_rewards: Optional[DungeonReward] = Field(None, description="Rewards for subsequent clears.")
