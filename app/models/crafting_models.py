from typing import List, Dict, Optional
from pydantic import BaseModel, Field

class EnhancementConfig(BaseModel):
    """
    Configuration for item enhancement.
    """
    cost_formula: str = Field(..., description="Formula for cost calculation based on level")
    resource_id: str = Field("gold", description="Resource ID required for enhancement.")
    max_level: int = Field(20, description="Maximum enhancement level.")
    success_rate_base: float = Field(1.0, description="Base success rate.")
    success_rate_decay: float = Field(0.0, description="Decay in success rate per level.")

class SocketingConfig(BaseModel):
    """
    Configuration for item socketing.
    """
    unlock_level_interval: int = Field(5, description="Levels required to unlock a socket.")
    max_sockets: int = Field(3, description="Maximum number of sockets.")
    cost: int = Field(1000, description="Cost to socket.")
    resource_id: str = Field("gold", description="Resource ID required.")

class RefiningConfig(BaseModel):
    """
    Configuration for item refining (rerolling affixes).
    """
    cost: int = Field(500, description="Cost to refine.")
    resource_id: str = Field("gold", description="Resource ID required.")

class CraftingConfig(BaseModel):
    """
    Root configuration for the crafting system.
    """
    enhancement: EnhancementConfig
    socketing: SocketingConfig
    refining: RefiningConfig

class AffixDef(BaseModel):
    """
    Definition of a single affix.
    """
    attr_id: str = Field(..., description="Attribute ID modified by this affix.")
    min: float = Field(..., description="Minimum value.")
    max: float = Field(..., description="Maximum value.")

class AffixGroup(BaseModel):
    """
    Group of affixes (e.g., 'offensive', 'defensive').
    """
    id: str = Field(..., description="Group ID.")
    affixes: List[AffixDef] = Field(..., description="List of possible affixes in this group.")

class QualityRule(BaseModel):
    """
    Rules for affix generation based on item quality.
    """
    group_weights: Dict[str, int] = Field(..., description="Weights for selecting affix groups.")
    count: int = Field(..., description="Number of affixes to generate.")

class AffixConfig(BaseModel):
    """
    Root configuration for affixes.
    """
    groups: List[AffixGroup]
    quality_rules: Dict[str, QualityRule]
    max_level: int = 20
    success_rate_base: float = 1.0
    success_rate_decay: float = 0.0

class SocketingConfig(BaseModel):
    unlock_level_interval: int = 5
    max_sockets: int = 3
    cost: int = 1000
    resource_id: str = Field("gold")

class RefiningConfig(BaseModel):
    cost: int = 500
    resource_id: str = Field("gold")

class CraftingConfig(BaseModel):
    enhancement: EnhancementConfig
    socketing: SocketingConfig
    refining: RefiningConfig

class AffixDef(BaseModel):
    attr_id: str
    min: float
    max: float

class AffixGroup(BaseModel):
    id: str
    affixes: List[AffixDef]

class QualityRule(BaseModel):
    group_weights: Dict[str, int]
    count: int

class AffixConfig(BaseModel):
    groups: List[AffixGroup]
    quality_rules: Dict[str, QualityRule]
