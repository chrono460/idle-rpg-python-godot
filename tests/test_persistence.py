import pytest
import pytest_asyncio
import time
import os
import aiosqlite
import asyncio
from app.ecs.world import World
from app.components.attribute_component import AttributeComponent
from app.components.inventory_component import InventoryComponent
from app.components.progression_component import ProgressionComponent
from app.systems.persistence_system import PersistenceSystem
from app.models.persistence_models import PlayerSaveSchema, OfflineConfig
from app.systems.offline_system import OfflineProgressionSystem
from app.database import db_manager, DB_PATH
from unittest.mock import MagicMock

TEST_DB = "test_game_save.db"

@pytest_asyncio.fixture
async def persistence_setup():
    # Setup
    if os.path.exists(TEST_DB):
        os.remove(TEST_DB)

    # Override global DB path for testing
    old_path = db_manager.db_path
    db_manager.db_path = TEST_DB

    # Force init
    await db_manager.init_tables()

    sys = PersistenceSystem()
    yield sys

    # Teardown
    await db_manager.close()
    if os.path.exists(TEST_DB):
        os.remove(TEST_DB)
    db_manager.db_path = old_path

@pytest.fixture
def world():
    return World()

@pytest.mark.asyncio
async def test_save_and_load_player(persistence_setup, world):
    persistence_sys = persistence_setup
    user_id = "user_123"
    entity_obj = world.create_entity()
    entity_id = entity_obj.uid

    # Setup components
    attr = AttributeComponent(base_values={"level": 5.0})
    world.add_component(entity_id, attr)

    inv = InventoryComponent()
    inv.add_item({"id": "sword_01", "count": 1})
    # Add gold as item
    inv.add_item("item_currency_gold", 100)
    world.add_component(entity_id, inv)

    # Save (Async)
    await persistence_sys.save_player(user_id, entity_id, world)

    # Check DB file exists
    assert os.path.exists(TEST_DB)

    # Verify DB content manually (Async)
    async with aiosqlite.connect(TEST_DB) as conn:
        cursor = await conn.execute("SELECT user_id, data FROM player_saves WHERE user_id=?", (user_id,))
        row = await cursor.fetchone()
        assert row is not None
        assert row[0] == user_id

    # Load into a new world (simulating restart)
    new_world = World()
    result = await persistence_sys.load_player(user_id, new_world)

    assert result is not None
    loaded_eid, save_schema = result

    assert loaded_eid is not None
    assert isinstance(save_schema, PlayerSaveSchema)

    # Verify Components Restored
    new_attr = new_world.get_component(loaded_eid, AttributeComponent)
    assert new_attr.base_values["level"] == 5.0

    new_inv = new_world.get_component(loaded_eid, InventoryComponent)
    # Check for sword and gold
    assert new_inv.get_item_count("sword_01") == 1
    assert new_inv.get_item_count("item_currency_gold") == 100

    # (Deprecated) Verify save schema structure logic
    #found_gold = False
    #for item in save_schema.inventory:
    #    if item.id == "item_currency_gold":
    #        assert item.count == 100
    #        found_gold = True
    #assert found_gold

# Offline tests

def test_offline_gain_calculation():
    config = OfflineConfig(base_rate=10.0, resource_id="item_currency_gold", max_offline_time=1000)
    sys = OfflineProgressionSystem(config)

    last_time = 1000.0
    current_time = 1050.0 # 50 seconds later

    # Need mock world/entity for the new signature, though generic resource calc doesn't use them deeply
    mock_world = MagicMock()
    mock_entity_uid = "dummy"
    # Ensure has_component returns false for ProgressionComponent to skip exp logic
    mock_world.has_component.return_value = False

    gains = sys.calculate_gains(last_time, current_time, mock_entity_uid, mock_world)
    assert gains["item_currency_gold"] == 500.0 # 50 * 10

def test_offline_gain_max_cap():
    # Note: 'exp' is now handled specially via ProgressionComponent.
    # To test max cap on generic resources, use a generic attribute or item.
    config = OfflineConfig(base_rate=1.0, resource_id="generic_resource", max_offline_time=100)
    sys = OfflineProgressionSystem(config)

    last_time = 1000.0
    current_time = 2000.0 # 1000 seconds later, cap is 100

    mock_world = MagicMock()
    mock_world.has_component.return_value = False

    gains = sys.calculate_gains(last_time, current_time, "dummy", mock_world)
    assert gains["generic_resource"] == 100.0 # 100 * 1

def test_offline_gain_negative_time():
    config = OfflineConfig(base_rate=1.0, resource_id="item_currency_gold")
    sys = OfflineProgressionSystem(config)

    last_time = 2000.0
    current_time = 1000.0 # Back in time

    mock_world = MagicMock()
    # Mocks for has_component to return false to avoid the EXP logic crash
    mock_world.has_component.return_value = False

    gains = sys.calculate_gains(last_time, current_time, "dummy", mock_world)
    assert gains == {}

def test_apply_offline_gains_item(world):
    entity_obj = world.create_entity()
    entity_id = entity_obj.uid

    inv = InventoryComponent()
    inv.add_item("item_currency_gold", 100)
    world.add_component(entity_id, inv)

    config = OfflineConfig(base_rate=1.0, resource_id="item_currency_gold")
    sys = OfflineProgressionSystem(config)

    gains = {"item_currency_gold": 50.0}
    sys.apply_gains(time.time(), entity_id, world, gains)

    assert inv.get_item_count("item_currency_gold") == 150

def test_apply_offline_gains_attribute(world):
    entity_obj = world.create_entity()
    entity_id = entity_obj.uid

    # Renamed "exp" to "some_attr" because "exp" is now special cased to ProgressionComponent
    attr = AttributeComponent(base_values={"some_attr": 100.0})
    world.add_component(entity_id, attr)

    config = OfflineConfig(base_rate=1.0, resource_id="some_attr")
    sys = OfflineProgressionSystem(config)

    gains = {"some_attr": 50.0}
    sys.apply_gains(time.time(), entity_id, world, gains)

    assert attr.base_values["some_attr"] == 150.0

def test_apply_offline_gains_sp(world):
    # New test for the special SP handling
    entity_obj = world.create_entity()
    entity_id = entity_obj.uid

    prog = ProgressionComponent(current_sp=100.0, last_tick=1000.0)
    world.add_component(entity_id, prog)

    config = OfflineConfig(base_rate=1.0, resource_id="gold")
    sys = OfflineProgressionSystem(config)

    gains = {"sp": 500.0}
    sys.apply_gains(time.time(), entity_id, world, gains)

    assert prog.current_sp == 600.0
    assert prog.last_tick > 1000.0 # Should update to now
