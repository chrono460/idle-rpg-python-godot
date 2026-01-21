from typing import List, Dict, Any, Union
from dataclasses import dataclass, field
from app.ecs.component import Component

@dataclass
class InventoryComponent(Component):
    """
    Component to store entity inventory (items).

    Attributes:
        capacity (int): Maximum number of items (or slots).
        items (List[Dict[str, Any]]): List of items. Each item is a dictionary representing the item data.
        _version (int): Internal version counter, increments on any change. Used for dirty checking.
    """
    capacity: int = 20
    items: List[Dict[str, Any]] = field(default_factory=list)
    _version: int = 0

    def add_item(self, item: Union[Dict[str, Any], str], count: int = 1, data: Dict[str, Any] = None) -> bool:
        """
        Add an item to the inventory.

        Args:
            item (Union[Dict[str, Any], str]): Can be a dictionary (full item data) OR a string (item_id for simple resource).
            count (int, optional): Number of items to add. Only used if item is a string ID or if logic supports stacking. Defaults to 1.
            data (Dict[str, Any], optional): Optional data dictionary to merge (only used if item is a string ID). Defaults to None.

        Returns:
            bool: True if the item was successfully added, False if inventory is full.
        """
        # Security: Prevent adding negative or zero items (unless intended, but usually dangerous)
        if count <= 0:
            return False

        success = False
        # Case 1: item is a dict (Legacy/Full Item support)
        if isinstance(item, dict):
            # Security: Validate internal count of dict item
            if item.get("count", 1) <= 0:
                return False

            # If it's a stackable item (has ID), try to stack
            item_id = item.get("id")
            if item_id:
                # Try to find existing stack
                # Note: We should only stack if 'data' is compatible or empty.
                # For simplicity, if it has 'data' (like equipment), we typically don't stack unless identical.
                # But here we assume basic stacking.
                for existing in self.items:
                    if existing.get("id") == item_id:
                        # Simple Stack
                        existing["count"] = existing.get("count", 1) + item.get("count", 1)
                        success = True
                        break

            # If not stackable or no ID, append
            if not success and len(self.items) < self.capacity:
                self.items.append(item)
                success = True

        # Case 2: item is a string (ID) - e.g. "gold" or "sword_01"
        elif isinstance(item, str):
            item_id = item

            # If we have custom data (e.g. equipment stats), we treat it as unique and do NOT stack
            # unless the existing item has identical data (complex check).
            if data:
                # Try to find identical stack first
                for existing in self.items:
                    if existing.get("id") == item_id and existing.get("data") == data:
                        existing["count"] = existing.get("count", 1) + count
                        success = True
                        break

                # New Slot
                if not success and len(self.items) < self.capacity:
                    new_item = {"id": item_id, "count": count, "data": data}
                    self.items.append(new_item)
                    success = True

            else:
                # Try to stack (Resource / Simple Item)
                for existing in self.items:
                    if existing.get("id") == item_id and not existing.get("data"):
                        existing["count"] = existing.get("count", 1) + count
                        success = True
                        break

                # New slot
                if not success and len(self.items) < self.capacity:
                    self.items.append({"id": item_id, "count": count})
                    success = True

        if success:
            self._version += 1
        return success

    def get_item_count(self, item_id: str) -> int:
        """
        Counts total amount of a specific item ID in the inventory.

        Args:
            item_id (str): The ID of the item to count.

        Returns:
            int: The total count of the item.
        """
        total = 0
        for item in self.items:
            if item.get("id") == item_id:
                total += item.get("count", 1)
        return total

    def remove_item(self, item_id: str, count: int = 1) -> bool:
        """
        Removes a specified amount of an item from the inventory.

        Args:
            item_id (str): The ID of the item to remove.
            count (int, optional): The quantity to remove. Defaults to 1.

        Returns:
            bool: True if removal was successful (sufficient quantity existed), False otherwise.
        """
        # Security: Prevent removing negative amounts (which would add items)
        if count <= 0:
            return False

        if self.get_item_count(item_id) < count:
            return False

        remaining_to_remove = count
        # Iterate backwards to safely remove
        for i in range(len(self.items) - 1, -1, -1):
            item = self.items[i]
            if item.get("id") == item_id:
                current_count = item.get("count", 1)
                if current_count > remaining_to_remove:
                    item["count"] = current_count - remaining_to_remove
                    remaining_to_remove = 0
                    break
                else:
                    remaining_to_remove -= current_count
                    self.items.pop(i)

            if remaining_to_remove == 0:
                break

        self._version += 1
        return True
