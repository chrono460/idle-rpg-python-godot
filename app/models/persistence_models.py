from typing import List, Dict, Any, Optional
from pydantic import BaseModel, Field

class ItemSchema(BaseModel):
    """
    Schema for an item in the inventory.
    """
    id: str
    count: int = 1
    data: Dict[str, Any] = Field(default_factory=dict)

class ShopState(BaseModel):
    """
    Tracks the state of a specific shop for a player.
    """
    shop_id: str
    last_refresh_time: float = 0.0
    # For limited stock items: item_index/id -> count purchased
    # If dynamic shop uses slot index, we track by index.
    purchased_items: Dict[str, int] = Field(default_factory=dict)

class PlayerSaveSchema(BaseModel):
    """
    Schema for persisting player state.
    """
    user_id: str
    data: Dict[str, Any] = Field(..., description="Serialized ECS components data")
    timestamp: float = Field(..., description="Timestamp of the last save")

    # Roadmap requirement: PlayerSaveSchema (level, inventory, timestamp, current_seed_state).
    # Gold is now an item in the inventory.

    level: int = 1
    inventory: List[ItemSchema] = Field(default_factory=list) # Deprecated
    # equipment: Dict[str, ItemSchema] = Field(default_factory=dict, description="Equipped items (Slot -> ItemSchema).") # Deprecated, now in `data`
    # We keep the field optional/default for backward compat if strict parsing is off, or just remove it.
    # User said "Safely assume no UUID refs" and implied I can break things.
    # I will remove it to force deep serialization.
    # Actually, let's keep it as Optional but deprecated to avoid crash on old saves if they exist (though user said I can assume clean slate mostly, better safe)
    # But wait, if I remove it, pydantic ignores it on load unless `extra='forbid'`.
    # I'll just remove it from the schema definition.

    current_seed_state: Optional[tuple] = Field(None, description="State of the random seed for determinism")

    # (Deprecated) Shop States
    shop_states: Dict[str, ShopState] = Field(default_factory=dict, description="State of shops (purchases, refresh) for the player.")

class OfflineConfig(BaseModel):
    """
    Configuration for offline progression.
    """
    base_rate: float = Field(..., description="Base gain rate per second.")
    resource_id: str = Field("item_currency_gold", description="The ID to increase (e.g., 'item_currency_gold' or 'attr_exp').")
    max_offline_time: int = Field(86400, description="Maximum offline time in seconds (e.g. 24 hours).")

class AuctionListingSchema(BaseModel):
    """
    Schema for an auction house listing.
    """
    listing_id: str
    seller_id: str
    item_id: str
    item_count: int
    item_data: Dict[str, Any] = Field(default_factory=dict)

    currency: str
    price: int  # Buyout price or Starting bid
    is_bid: bool = False
    current_bid: int = 0
    high_bidder_id: Optional[str] = None

    # New Fields for Blind Auction
    is_blind: bool = False
    blind_bidders: List[str] = Field(default_factory=list) # List of user_ids who have bid

    created_at: float
    expires_at: float
