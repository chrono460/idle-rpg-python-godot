import pytest
from app.ecs.world import World
from app.ecs.entity import Entity
from app.components.inventory_component import InventoryComponent
from app.components.equipment import EquipmentComponent, ItemEnhancementComponent, AffixComponent
from app.components.attribute_component import AttributeComponent
from app.systems.equipment_crafting_system import EquipmentCraftingSystem
from app.models.config_models import GameConfig, ItemDefinition
from app.models.crafting_models import CraftingConfig, EnhancementConfig, RefiningConfig, SocketingConfig, AffixConfig, AffixGroup, AffixDef, QualityRule

@pytest.fixture
def mock_config():
    return GameConfig(
        crafting=CraftingConfig(
            enhancement=EnhancementConfig(
                cost_formula="level * 10",
                resource_id="gold",
                max_level=5,
                success_rate_base=1.0
            ),
            socketing=SocketingConfig(
                unlock_level_interval=2,
                max_sockets=2,
                cost=100,
                resource_id="gold"
            ),
            refining=RefiningConfig(
                cost=50,
                resource_id="gold"
            )
        ),
        affixes=AffixConfig(
            groups=[
                AffixGroup(id="group1", affixes=[AffixDef(attr_id="str", min=1, max=5)])
            ],
            quality_rules={
                "common": QualityRule(group_weights={"group1": 1}, count=1)
            }
        ),
        items=[ItemDefinition(
            id= "item_weapon_iron_sword",
            name= "Iron Sword",
            type= "equipment",
            stackable= False,
            base_price= 150,
            description= "A basic iron sword.",
            craftable= True,
            slot_type= "weapon",
            base_stats= { "attr_atk": 10.0 }),
            ItemDefinition(
            id= "gem_ruby",
            name= "Gem Ruby",
            type= "gem",
            stackable= True,
            base_price= 400,
            description= "A ruby gem.",
            base_stats= { "attr_atk": 10.0 })
        ]
    )

@pytest.fixture
def world_and_system(mock_config):
    world = World()
    system = EquipmentCraftingSystem(mock_config)
    system.world = world # Manually inject world since System usually gets it via register
    return world, system

def test_enhance_success(world_and_system):
    world, system = world_and_system

    # Player with Gold
    player = world.create_entity()
    inv = InventoryComponent()
    inv.add_item("gold", 100)
    world.add_component(player.uid, inv)

    # Item
    item = world.create_entity()
    item.tags.add(f"item_id:item_weapon_iron_sword")
    enh = ItemEnhancementComponent(level=0)
    world.add_component(item.uid, enh)

    # Enhance (Cost 0*10 = 0? No, level+1=1 -> 10)
    # level 0 -> 1 cost: (0+1)*10 = 10
    result = system.enhance(world, str(player.uid), str(item.uid))

    assert result["success"] is True
    assert enh.level == 1
    assert inv.get_item_count("gold") == 90

def test_enhance_fail_cost(world_and_system):
    world, system = world_and_system
    player = world.create_entity()
    inv = InventoryComponent()
    inv.add_item("gold", 5) # Not enough (need 10)
    world.add_component(player.uid, inv)

    item = world.create_entity()
    item.tags.add(f"item_id:item_weapon_iron_sword")
    enh = ItemEnhancementComponent(level=0)
    world.add_component(item.uid, enh)

    result = system.enhance(world, str(player.uid), str(item.uid))

    assert result["success"] is False
    assert enh.level == 0
    assert inv.get_item_count("gold") == 5

def test_refine(world_and_system):
    world, system = world_and_system

    player = world.create_entity()
    inv = InventoryComponent()
    inv.add_item("gold", 100)
    world.add_component(player.uid, inv)

    item = world.create_entity()
    item.tags.add(f"item_id:item_weapon_iron_sword")
    affix = AffixComponent(quality="common")
    world.add_component(item.uid, affix)

    # Refine
    result = system.refine(world, str(player.uid), str(item.uid), seed=123)

    assert result["success"] is True
    # The new affixes should be in pending_affixes, not applied immediately
    assert affix.pending_affixes is not None
    assert "str" in affix.pending_affixes
    assert 1 <= affix.pending_affixes["str"] <= 5
    # Gold should be consumed on roll
    assert inv.get_item_count("gold") == 50

    # Confirm
    system.refine_confirm(world, str(player.uid), str(item.uid))
    assert affix.pending_affixes is None
    assert "str" in affix.affixes

def test_socket(world_and_system):
    world, system = world_and_system

    player = world.create_entity()
    inv = InventoryComponent()
    inv.add_item("gold", 200)
    inv.add_item("gem_ruby", 1)
    world.add_component(player.uid, inv)

    item = world.create_entity()
    item.tags.add(f"item_id:item_weapon_iron_sword")
    # Level 2 unlocks 1 socket (interval 2: 1 + 2//2 = 2? No formula was 1 + level // interval)
    # 1 + 0//2 = 1 socket default
    enh = ItemEnhancementComponent(level=0, max_sockets=1)
    world.add_component(item.uid, enh)

    # Socket
    result = system.socket(world, str(player.uid), str(item.uid), "gem_ruby")

    assert result["success"] is True
    assert "gem_ruby" in enh.sockets
    assert inv.get_item_count("gem_ruby") == 0
    assert inv.get_item_count("gold") == 100

def test_socket_full(world_and_system):
    world, system = world_and_system

    player = world.create_entity()
    inv = InventoryComponent()
    inv.add_item("item_currency_gold", 200)
    inv.add_item("gem_ruby", 1)
    world.add_component(player.uid, inv)

    item = world.create_entity()
    item.tags.add(f"item_id:item_weapon_iron_sword")
    enh = ItemEnhancementComponent(level=0, max_sockets=1, sockets=["existing_gem"])
    world.add_component(item.uid, enh)

    result = system.socket(world, str(player.uid), str(item.uid), "gem_ruby")

    assert result["success"] is False
    assert len(enh.sockets) == 1
