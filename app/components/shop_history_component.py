from typing import List, Dict, Any, Optional
import time
from dataclasses import dataclass, field
from app.ecs.component import Component

@dataclass
class ShopHistoryComponent(Component):
    """
    Component to store shop purchase history runtime.

    Attributes:
        states (Dict[str, Dict[str, Any]]): Mapping of shop_id to state dictionary.
            State format: { "last_refresh": float, "purchases": { slot_index: count } }
    """
    # shop_id -> { last_refresh: float, purchases: { slot_index: count } }
    states: Dict[str, Dict[str, Any]] = field(default_factory=dict)

    def get_purchased_count(self, shop_id: str, slot_index: int, current_time: float, refresh_rule: str) -> int:
        """
        Gets the number of times an item has been purchased from a specific slot.

        Args:
            shop_id (str): The ID of the shop.
            slot_index (int): The index of the slot in the shop.
            current_time (float): The current timestamp.
            refresh_rule (str): The refresh rule for the shop (e.g., "DAILY").

        Returns:
            int: The purchase count.
        """
        state = self.states.get(shop_id, {})
        last_refresh = state.get("last_refresh", 0)

        # Lazy reset check for DAILY
        if refresh_rule == "DAILY":
             last_date = time.strftime("%Y-%m-%d", time.gmtime(last_refresh))
             curr_date = time.strftime("%Y-%m-%d", time.gmtime(current_time))
             if last_date != curr_date:
                 return 0

        purchases = state.get("purchases", {})
        return purchases.get(str(slot_index), 0)

    def record_purchase(self, shop_id: str, slot_index: int, count: int, current_time: float, refresh_rule: str = "DAILY"):
        """
        Records a purchase from a shop slot.

        Args:
            shop_id (str): The ID of the shop.
            slot_index (int): The index of the slot.
            count (int): The number of items purchased.
            current_time (float): The current timestamp.
            refresh_rule (str, optional): The refresh rule for the shop. Defaults to "DAILY".
        """
        if shop_id not in self.states:
            self.states[shop_id] = {"last_refresh": current_time, "purchases": {}}

        state = self.states[shop_id]
        last_refresh = state.get("last_refresh", 0)

        # Check reset logic before recording
        if refresh_rule == "DAILY":
             last_date = time.strftime("%Y-%m-%d", time.gmtime(last_refresh))
             curr_date = time.strftime("%Y-%m-%d", time.gmtime(current_time))
             if last_date != curr_date:
                 # Reset state for new day
                 state["purchases"] = {}

        purchases = state["purchases"]
        slot_key = str(slot_index)
        purchases[slot_key] = purchases.get(slot_key, 0) + count
        state["last_refresh"] = current_time
