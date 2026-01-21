import pytest
import time
from unittest.mock import MagicMock
from app.ecs.world import World
from app.ecs.entity import Entity
from app.components.inventory_component import InventoryComponent
from app.components.equipment import EquipmentComponent, ItemEnhancementComponent, AffixComponent
from app.components.attribute_component import AttributeComponent
from app.systems.equipment_system import EquipmentSystem
from app.models.config_models import GameConfig, ItemDefinition

# --- Fixtures ---

@pytest.fixture
def mock_config():
    config = GameConfig()

    # Define a weapon item
    sword = ItemDefinition(
        id="sword_01",
        name="Iron Sword",
        type="equipment",
        slot_type="weapon",
        base_stats={"attr_atk": 10.0}
    )

    # Define a non-equipment item
    potion = ItemDefinition(
        id="potion_01",
        name="Health Potion",
        type="consumable"
    )

    config.items = [sword, potion]
    return config

@pytest.fixture
def world():
    return World()

@pytest.fixture
def equipment_system(mock_config):
    return EquipmentSystem(mock_config)

@pytest.fixture
def player_entity(world):
    return world.create_entity(
        InventoryComponent(),
        EquipmentComponent(),
        AttributeComponent(base_values={"attr_str": 10.0})
    )

# --- Tests ---

def test_equip_item_success(world, equipment_system, player_entity):
    # Setup: Add item to inventory
    inv = world.get_component(player_entity.uid, InventoryComponent)
    inv.add_item("sword_01", 1, {"enhancement": {"level": 1}})

    # Action: Equip
    result = equipment_system.equip_item(world, player_entity.uid, "sword_01")

    # Verify Result
    assert result["success"] is True
    assert result["slot"] == "weapon"

    # Verify Inventory: Should be empty
    assert inv.get_item_count("sword_01") == 0

    # Verify Equipment: Slot should have an entity
    eq_comp = world.get_component(player_entity.uid, EquipmentComponent)
    equipped_uid = eq_comp.get_equipped("weapon")
    assert equipped_uid is not None

    # Verify Equipped Entity (Inflation)
    equipped_entity = world._entities[equipped_uid]

    # Check Stats (AttributeComponent)
    assert world.has_component(equipped_uid, AttributeComponent)
    attr = world.get_component(equipped_uid, AttributeComponent)
    assert attr.base_values["attr_atk"] == 10.0

    # Check Dynamic Data (Enhancement)
    assert world.has_component(equipped_uid, ItemEnhancementComponent)
    enh = world.get_component(equipped_uid, ItemEnhancementComponent)
    assert enh.level == 1

    # Check Tag
    assert f"item_id:sword_01" in equipped_entity.tags

def test_equip_non_existent_item(world, equipment_system, player_entity):
    result = equipment_system.equip_item(world, player_entity.uid, "invalid_item")
    assert result["success"] is False
    assert "Unknown item_id" in result["message"]

def test_equip_item_not_in_inventory(world, equipment_system, player_entity):
    result = equipment_system.equip_item(world, player_entity.uid, "sword_01")
    assert result["success"] is False
    assert "not in inventory" in result["message"]

def test_equip_non_equipment(world, equipment_system, player_entity):
    inv = world.get_component(player_entity.uid, InventoryComponent)
    inv.add_item("potion_01", 1)

    result = equipment_system.equip_item(world, player_entity.uid, "potion_01")
    assert result["success"] is False
    assert "not equipment" in result["message"]

def test_unequip_item(world, equipment_system, player_entity):
    # Setup: Equip first
    inv = world.get_component(player_entity.uid, InventoryComponent)
    inv.add_item("sword_01", 1, {"enhancement": {"level": 5}})
    equipment_system.equip_item(world, player_entity.uid, "sword_01")

    eq_comp = world.get_component(player_entity.uid, EquipmentComponent)
    equipped_uid_before = eq_comp.get_equipped("weapon")
    assert equipped_uid_before is not None

    # Action: Unequip
    result = equipment_system.unequip_item(world, player_entity.uid, "weapon")

    # Verify Result
    assert result["success"] is True
    assert result["slot"] == "weapon"

    # Verify Equipment Slot Empty
    assert eq_comp.get_equipped("weapon") is None

    # Verify Inventory: Item returned
    assert inv.get_item_count("sword_01") == 1

    # Verify Data Persisted (Deflation)
    item = inv.items[0]
    assert item["id"] == "sword_01"
    assert item["data"]["enhancement"]["level"] == 5

    # Verify Entity Destroyed
    assert equipped_uid_before not in world._entities

def test_equip_swap(world, equipment_system, player_entity):
    # Setup: Equip Sword 1 (Level 1)
    inv = world.get_component(player_entity.uid, InventoryComponent)
    inv.add_item("sword_01", 1, {"enhancement": {"level": 1}})
    equipment_system.equip_item(world, player_entity.uid, "sword_01")

    # Verify Inventory empty
    assert inv.get_item_count("sword_01") == 0

    # Add Sword 2 (Level 99) to Inventory
    inv.add_item("sword_01", 1, {"enhancement": {"level": 99}})

    # Action: Equip Sword 2 (Should swap)
    result = equipment_system.equip_item(world, player_entity.uid, "sword_01")
    assert result["success"] is True

    # Verify Equipment
    eq_comp = world.get_component(player_entity.uid, EquipmentComponent)
    new_equipped_uid = eq_comp.get_equipped("weapon")
    enh = world.get_component(new_equipped_uid, ItemEnhancementComponent)
    assert enh.level == 99

    # Verify Inventory: Should have the old sword (Level 1)
    assert inv.get_item_count("sword_01") == 1
    item = inv.items[0]
    assert item["data"]["enhancement"]["level"] == 1

def test_deflate_all_equipment(world, equipment_system, player_entity):
    # Setup
    inv = world.get_component(player_entity.uid, InventoryComponent)
    inv.add_item("sword_01", 1, {"enhancement": {"level": 2}})
    equipment_system.equip_item(world, player_entity.uid, "sword_01")

    # Action
    data = equipment_system.deflate_all_equipment(world, player_entity.uid)

    # Verify
    assert "weapon" in data
    weapon_data = data["weapon"]
    assert weapon_data["id"] == "sword_01"
    assert weapon_data["data"]["enhancement"]["level"] == 2

def test_inflate_all_equipment(world, equipment_system, player_entity):
    # Setup data
    data = {
        "weapon": {
            "id": "sword_01",
            "count": 1,
            "data": {
                "enhancement": {"level": 3}
            }
        }
    }

    # Action
    equipment_system.inflate_all_equipment(world, player_entity.uid, data)

    # Verify
    eq_comp = world.get_component(player_entity.uid, EquipmentComponent)
    uid = eq_comp.get_equipped("weapon")
    assert uid is not None

    enh = world.get_component(uid, ItemEnhancementComponent)
    assert enh.level == 3

    attr = world.get_component(uid, AttributeComponent)
    assert attr.base_values["attr_atk"] == 10.0

def test_unequip_full_inventory(world, equipment_system, player_entity):
    # Setup: Equip first
    inv = world.get_component(player_entity.uid, InventoryComponent)
    # Add sword
    inv.add_item("sword_01", 1)
    equipment_system.equip_item(world, player_entity.uid, "sword_01")

    # Fill Inventory
    inv.capacity = 1
    inv.add_item("potion_01", 1) # Inventory now full (capacity 1, 1 item)

    # Action: Try Unequip
    result = equipment_system.unequip_item(world, player_entity.uid, "weapon")

    # Verify Result
    assert result["success"] is False
    assert "Full" in result["message"]

    # Verify Equipment still equipped
    eq_comp = world.get_component(player_entity.uid, EquipmentComponent)
    assert eq_comp.get_equipped("weapon") is not None

    # Verify Inventory Count
    assert inv.get_item_count("potion_01") == 1
    assert inv.get_item_count("sword_01") == 0

def test_swap_full_inventory_with_stack(world, equipment_system, player_entity):
    # Setup
    inv = world.get_component(player_entity.uid, InventoryComponent)
    inv.capacity = 1

    # 1. Equip a sword (Level 1)
    inv.add_item("sword_01", 1, {"enhancement": {"level": 1}})
    equipment_system.equip_item(world, player_entity.uid, "sword_01")
    # Inventory empty now

    # 2. Add stack of 2 items (Level 99)
    # Inventory full (1/1 slots)
    # Use full data structure to ensure matching during revert (deflation adds defaults for Affixes too)
    full_data = {
        "enhancement": {"level": 99, "exp": 0, "sockets": []},
        "affixes": {"stats": {}, "quality": "common"}
    }
    inv.add_item("sword_01", 2, full_data)

    # 3. Try to Equip one from the stack (swapping with Level 1)
    # equip_item will remove 1 from stack. Inventory still has 1 (Level 99). Slot occupied.
    # Then it tries to deflate Level 1 sword.
    # deflation needs a new slot (different data).
    # Inventory capacity is 1. Already occupied.
    # Should Fail and Revert.

    result = equipment_system.equip_item(world, player_entity.uid, "sword_01")

    # Verify Failure
    assert result["success"] is False
    assert "Full" in result.get("message", "") or "full" in result.get("message", "")

    # Verify State Reverted
    # Equipped should still be Level 1
    eq_comp = world.get_component(player_entity.uid, EquipmentComponent)
    equipped_uid = eq_comp.get_equipped("weapon")
    enh = world.get_component(equipped_uid, ItemEnhancementComponent)
    assert enh.level == 1

    # Inventory should still be Level 99 stack of 2
    assert inv.get_item_count("sword_01") == 2
    items = inv.items
    assert len(items) == 1
    assert items[0]["count"] == 2
    assert items[0]["data"]["enhancement"]["level"] == 99
