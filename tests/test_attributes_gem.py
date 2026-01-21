import pytest
from app.ecs.world import World
from app.components.attribute_component import AttributeComponent
from app.components.equipment import EquipmentComponent, ItemEnhancementComponent
from app.systems.attribute_system import AttributeCalculationSystem
from app.models.config_models import GameConfig, ItemDefinition

@pytest.fixture
def gem_config():
    # Setup minimal config with gems
    items = [
        ItemDefinition(id="gem_ruby", name="Ruby", type="material", base_stats={"attr_str": 10.0}),
        ItemDefinition(id="gem_sapphire", name="Sapphire", type="material", base_stats={"attr_int": 5.0}),
        ItemDefinition(id="sword", name="Sword", type="equipment") # Base item
    ]
    return GameConfig(items=items)

def test_gem_stats_applied(gem_config):
    world = World()
    system = AttributeCalculationSystem(gem_config)
    system.world = world

    # Create Player
    player = world.create_entity()
    attr = AttributeComponent(base_values={"attr_str": 10.0, "attr_int": 10.0})
    equip = EquipmentComponent()
    world.add_component(player.uid, attr)
    world.add_component(player.uid, equip)

    # Create Item with Sockets
    item = world.create_entity()
    item.tags.add("item_id:sword")
    enh = ItemEnhancementComponent(sockets=["gem_ruby", "gem_sapphire"])
    world.add_component(item.uid, enh)
    # Item needs AttributeComponent even if empty, or system handles it?
    # System checks for AttributeComponent on item for base stats.
    # But it checks ItemEnhancementComponent independently.

    # Equip Item
    equip.slots["weapon"] = item.uid

    # Calculate
    system.process(0)

    # Verify Stats
    # Base: 10
    # Ruby: +10 Str -> 20
    # Sapphire: +5 Int -> 15
    assert attr.final_values["attr_str"] == 20.0
    assert attr.final_values["attr_int"] == 15.0

def test_gem_stats_multiple_same(gem_config):
    world = World()
    system = AttributeCalculationSystem(gem_config)
    system.world = world

    player = world.create_entity()
    attr = AttributeComponent(base_values={"attr_str": 10.0})
    equip = EquipmentComponent()
    world.add_component(player.uid, attr)
    world.add_component(player.uid, equip)

    item = world.create_entity()
    enh = ItemEnhancementComponent(sockets=["gem_ruby", "gem_ruby"]) # 2 Rubies
    world.add_component(item.uid, enh)
    equip.slots["weapon"] = item.uid

    system.process(0)

    # Base 10 + 10 + 10 = 30
    assert attr.final_values["attr_str"] == 30.0
