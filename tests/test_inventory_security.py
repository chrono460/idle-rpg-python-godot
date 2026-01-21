import pytest
from app.components.inventory_component import InventoryComponent

class TestInventorySecurity:
    """
    Security regression tests for InventoryComponent.
    Ensures that negative values cannot be used to exploit inventory logic
    (e.g. duplicating items via negative removal).
    """

    def test_add_negative_item(self):
        inv = InventoryComponent()
        inv.add_item("gold", 100)
        initial_count = inv.get_item_count("gold")

        # Attempt to add negative amount
        success = inv.add_item("gold", -50)

        assert success is False, "Adding negative amount should fail"
        assert inv.get_item_count("gold") == initial_count, "Inventory count should not change"

    def test_add_zero_item(self):
        inv = InventoryComponent()
        inv.add_item("gold", 100)
        initial_count = inv.get_item_count("gold")

        success = inv.add_item("gold", 0)

        assert success is False, "Adding zero amount should fail"
        assert inv.get_item_count("gold") == initial_count

    def test_add_dict_negative_count(self):
        inv = InventoryComponent()
        inv.add_item("gold", 100)
        initial_count = inv.get_item_count("gold")

        # Attempt to add dict with negative count
        # This simulates a crafted item object with malicious data
        malicious_item = {"id": "gold", "count": -100}
        success = inv.add_item(malicious_item)

        assert success is False, "Adding item dict with negative count should fail"
        assert inv.get_item_count("gold") == initial_count

    def test_remove_negative_item_exploit(self):
        """
        Critical test for the specific vulnerability where removing negative items
        resulted in addition of items.
        """
        inv = InventoryComponent()
        inv.add_item("gold", 100)
        initial_count = inv.get_item_count("gold")

        # Attempt to remove negative amount (previously added items)
        success = inv.remove_item("gold", -50)

        assert success is False, "Removing negative amount should fail"
        assert inv.get_item_count("gold") == initial_count, "Inventory count should not change (prevent duplication)"

    def test_remove_zero_item(self):
        inv = InventoryComponent()
        inv.add_item("gold", 100)
        initial_count = inv.get_item_count("gold")

        success = inv.remove_item("gold", 0)

        assert success is False, "Removing zero amount should fail"
        assert inv.get_item_count("gold") == initial_count
