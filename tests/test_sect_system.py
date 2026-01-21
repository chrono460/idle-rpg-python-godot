import pytest
from app.ecs.world import World
from app.ecs.entity import Entity
from app.components.inventory_component import InventoryComponent
from app.components.sect_component import SectComponent
from app.systems.sect_system import SectSystem
from app.models.config_models import GameConfig, SectDefinition, ShopDefinition, ItemDefinition

@pytest.fixture
def sect_system_and_config():
    sect_def = SectDefinition(
        sect_id="test_sect",
        name="Test Sect",
        description="A test sect",
        ranks=["R1", "R2"],
        shop_id="test_shop"
    )
    shop_def = ShopDefinition(
        shop_id="test_shop",
        name="Test Shop",
        type="STATIC",
        currency_item="item_currency_sect_contribution",
        refresh_rule="DAILY",
        markup=1.0,
        static_items=["item_a"]
    )

    config = GameConfig()
    config.sects = [sect_def]
    config.shops = [shop_def]

    system = SectSystem(config)
    return system, config

def test_join_sect(sect_system_and_config):
    system, config = sect_system_and_config
    world = World()

    entity = world.create_entity(InventoryComponent())

    # 1. Test Join
    result = system.join_sect(world, entity.uid, "test_sect")
    assert result["success"] == True

    sect_comp = world.get_component(entity.uid, SectComponent)
    assert sect_comp is not None
    assert sect_comp.sect_id == "test_sect"
    assert sect_comp.rank_index == 0

    # 2. Test Double Join
    result = system.join_sect(world, entity.uid, "test_sect")
    assert result["success"] == False
    assert "Already" in result["message"]

def test_leave_sect(sect_system_and_config):
    system, config = sect_system_and_config
    world = World()

    entity = world.create_entity(InventoryComponent())
    system.join_sect(world, entity.uid, "test_sect")

    # 1. Test Leave
    result = system.leave_sect(world, entity.uid)
    assert result["success"] == True

    sect_comp = world.get_component(entity.uid, SectComponent)
    assert sect_comp.sect_id == ""

    # 2. Test Double Leave
    result = system.leave_sect(world, entity.uid)
    assert result["success"] == False

def test_get_sect_info(sect_system_and_config):
    system, config = sect_system_and_config
    world = World()

    entity = world.create_entity(InventoryComponent())

    # 1. Not in sect
    info = system.get_sect_info(world, entity.uid)
    assert info["in_sect"] == False
    assert len(info["available_sects"]) == 1

    # 2. In sect
    system.join_sect(world, entity.uid, "test_sect")

    # Add currency
    inv = world.get_component(entity.uid, InventoryComponent)
    inv.add_item("item_currency_sect_contribution", 100)

    info = system.get_sect_info(world, entity.uid)
    assert info["in_sect"] == True
    assert info["sect_id"] == "test_sect"
    assert info["rank_name"] == "R1"
    assert info["contribution"] == 100
    assert info["shop_id"] == "test_shop"
