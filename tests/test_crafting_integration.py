import pytest
from uuid import UUID
from app.ecs.world import World
from app.ecs.entity import Entity
from app.components.inventory_component import InventoryComponent
from app.components.equipment import EquipmentComponent, ItemEnhancementComponent, AffixComponent
from app.systems.equipment_crafting_system import EquipmentCraftingSystem
from app.systems.equipment_system import EquipmentSystem
from app.config_loader import ConfigLoader

@pytest.fixture
def crafting_setup():
    loader = ConfigLoader()
    # Ensure items.json has correct gold id
    loader.load_from_files(["data/game_config.json", "data/items.json", "data/crafting.json", "data/affixes.json"])

    world = World()
    crafting_sys = EquipmentCraftingSystem(loader.config)
    equip_sys = EquipmentSystem(loader.config)

    # Create Player
    player = world.create_entity(
        InventoryComponent(),
        EquipmentComponent(slots={})
    )

    return world, crafting_sys, equip_sys, player, loader.config

def test_enhance_flow(crafting_setup):
    world, crafting_sys, equip_sys, player, config = crafting_setup

    # 1. Add Craftable Item (Iron Sword)
    inv = world.get_component(player.uid, InventoryComponent)
    inv.add_item("item_weapon_iron_sword", 1)

    # 2. Add Resource (Gold)
    res_id = config.crafting.enhancement.resource_id
    # Assert correct resource ID from config update
    assert res_id == "item_currency_gold"
    inv.add_item(res_id, 1000)

    # 3. Equip Item
    res = equip_sys.equip_item(world, player.uid, "item_weapon_iron_sword")
    assert res["success"] is True
    item_entity_uid_str = res["entity_uid"]
    item_entity_uuid = UUID(item_entity_uid_str)

    # 4. Enhance
    craft_res = crafting_sys.enhance(world, str(player.uid), item_entity_uid_str)
    assert craft_res["success"] is True
    assert craft_res["new_level"] == 1

    # Check Component
    enh_comp = world.get_component(item_entity_uuid, ItemEnhancementComponent)
    assert enh_comp.level == 1

def test_enhance_not_craftable(crafting_setup):
    world, crafting_sys, equip_sys, player, config = crafting_setup

    # Inject Mock
    from app.models.config_models import ItemDefinition
    mock_item = ItemDefinition(
        id="mock_uncraftable_sword",
        name="Mock Sword",
        type="equipment",
        slot_type="weapon",
        craftable=False,
        base_stats={"attr_atk": 1}
    )

    crafting_sys._item_map["mock_uncraftable_sword"] = mock_item
    equip_sys._item_map["mock_uncraftable_sword"] = mock_item

    inv = world.get_component(player.uid, InventoryComponent)
    inv.add_item("mock_uncraftable_sword", 1)

    res = equip_sys.equip_item(world, player.uid, "mock_uncraftable_sword")
    assert res["success"] is True
    item_entity_uid_str = res["entity_uid"]

    res_id = config.crafting.enhancement.resource_id
    inv.add_item(res_id, 1000)

    craft_res = crafting_sys.enhance(world, str(player.uid), item_entity_uid_str)
    assert craft_res["success"] is False
    assert "not craftable" in craft_res["message"]

def test_refine_flow(crafting_setup):
    world, crafting_sys, equip_sys, player, config = crafting_setup

    # 1. Add Craftable Item
    inv = world.get_component(player.uid, InventoryComponent)
    inv.add_item("item_weapon_iron_sword", 1)

    # 2. Add Resource
    res_id = config.crafting.refining.resource_id
    assert res_id == "item_currency_gold"
    inv.add_item(res_id, 2000)

    # 3. Equip
    res = equip_sys.equip_item(world, player.uid, "item_weapon_iron_sword")
    item_entity_uid_str = res["entity_uid"]
    item_entity_uuid = UUID(item_entity_uid_str)

    # 4. Add Affix Component manually (Equip normally adds empty one if config says so,
    # but Iron Sword def in items.json doesn't have extra components listed, but EquipmentSystem adds default empty AffixComponent?
    # Checking EquipmentSystem._inflate: it adds AffixComponent with dynamic_data.
    # So it exists.

    # 5. Refine
    # We need a seed.
    seed = 12345
    craft_res = crafting_sys.refine(world, str(player.uid), item_entity_uid_str, seed)

    if not craft_res["success"]:
        print(f"Refine Failed: {craft_res['message']}")

    assert craft_res["success"] is True
    assert "new_affixes" in craft_res

    # Verify pending state
    affix_comp = world.get_component(item_entity_uuid, AffixComponent)
    assert affix_comp.pending_affixes is not None
    assert len(affix_comp.pending_affixes) > 0

    # Confirm
    crafting_sys.refine_confirm(world, str(player.uid), item_entity_uid_str)
    assert affix_comp.pending_affixes is None
    assert len(affix_comp.affixes) > 0

def test_socket_flow(crafting_setup):
    world, crafting_sys, equip_sys, player, config = crafting_setup

    # 1. Add Craftable Item
    inv = world.get_component(player.uid, InventoryComponent)
    inv.add_item("item_weapon_iron_sword", 1)

    # 2. Add Gem
    inv.add_item("item_rare_gem", 1)
    res_id = config.crafting.socketing.resource_id
    assert res_id == "item_currency_gold"
    inv.add_item(res_id, 5000)

    # 3. Equip
    res = equip_sys.equip_item(world, player.uid, "item_weapon_iron_sword")
    item_entity_uid_str = res["entity_uid"]
    item_entity_uuid = UUID(item_entity_uid_str)

    # 4. Socketing requires slots unlocked.
    # Logic: unlocked = 1 + (level // interval).
    # Default level 0. interval=5. unlocked = 1 + 0 = 1.
    # So we should be able to socket 1 gem immediately.

    craft_res = crafting_sys.socket(world, str(player.uid), item_entity_uid_str, "item_rare_gem")

    if not craft_res["success"]:
        print(f"Socket Failed: {craft_res['message']}")

    assert craft_res["success"] is True

    # Verify component
    enh_comp = world.get_component(item_entity_uuid, ItemEnhancementComponent)
    assert "item_rare_gem" in enh_comp.sockets
