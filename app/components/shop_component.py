from dataclasses import dataclass, field
from typing import List, Optional
from app.ecs.component import Component

@dataclass
class ShopComponent(Component):
    """
    Component to define a Shop entity.

    Attributes:
        shop_id (str): Unique identifier for the shop.
        shop_type (str): Type of shop ("STATIC" or "DYNAMIC").
        currency_item (str): The item ID used as currency (default: "item_currency_gold").
        refresh_rule (str): Rule for refreshing inventory ("DAILY", "WEEKLY", or "Duration").
        markup (float): Price multiplier (1.0 = base price).
        static_items (List[str]): List of item IDs for STATIC shops.
        generation_pool_id (str): ID of the generation pool for DYNAMIC shops.
        max_slots (int): Maximum number of slots for the shop.
    """
    shop_id: str = ""
    shop_type: str = "STATIC"  # STATIC or DYNAMIC
    currency_item: str = "item_currency_gold"
    refresh_rule: str = "DAILY" # DAILY, WEEKLY, or Duration
    markup: float = 1.0 # Price multiplier (1.0 = base price)

    # For STATIC shops: Fixed list of items
    static_items: List[str] = field(default_factory=list) # List of item IDs

    # For DYNAMIC shops: Generation Pool ID
    generation_pool_id: str = ""
    max_slots: int = 10
