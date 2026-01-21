import pytest
from unittest.mock import MagicMock
from app.ecs.world import World
from app.systems.equipment_crafting_system import EquipmentCraftingSystem
from app.components.equipment import AffixComponent, EquipmentComponent
from app.components.inventory_component import InventoryComponent
from app.models.config_models import GameConfig, ItemDefinition
from app.models.crafting_models import CraftingConfig, AffixConfig, AffixGroup, AffixDef, QualityRule

# Mock Config
def get_mock_config():
    config = MagicMock(spec=GameConfig)
    config.crafting = MagicMock(spec=CraftingConfig)
    config.crafting.refining = MagicMock()
    config.crafting.refining.resource_id = "gold"
    config.crafting.refining.cost = 100

    config.affixes = MagicMock(spec=AffixConfig)

    # Mock Affix Def
    affix_def = MagicMock(spec=AffixDef)
    affix_def.attr_id = "str"
    affix_def.min = 10
    affix_def.max = 20

    # Mock Group
    group = MagicMock(spec=AffixGroup)
    group.id = "group1"
    group.affixes = [affix_def]
    config.affixes.groups = [group]

    # Mock Rule
    rule = MagicMock(spec=QualityRule)
    rule.group_weights = {"group1": 100}
    rule.count = 1
    config.affixes.quality_rules = {"common": rule}

    # Mock Items
    item_def = MagicMock()
    item_def.id = "sword"
    item_def.craftable = True
    config.items = [item_def]

    return config

@pytest.fixture
def crafting_system():
    return EquipmentCraftingSystem(get_mock_config())

@pytest.fixture
def world():
    return World()

def test_refine_flow(crafting_system, world):
    # Setup Entities
    from uuid import uuid4
    player_uid = uuid4()
    item_uid = uuid4()

    # Player Inventory
    inv = InventoryComponent()
    inv.add_item("gold", 1000)
    world.create_entity(inv)
    # Hack: set uid to match player_uid logic
    # In real world, create_entity makes new UID.
    # We need to manually set it or use the one created.
    # But tests use arbitrary strings usually.
    # Let's align with how World works.

    # Re-do setup properly
    inv = InventoryComponent()
    inv.add_item("gold", 1000)
    player_ent = world.create_entity(inv)
    player_uid = player_ent.uid

    # Item Entity (Equipped)
    affix_comp = AffixComponent(affixes={"old": 5}, quality="common")
    # Tagging as if inflated
    item_ent = world.create_entity(affix_comp)
    item_ent.tags.add("item_id:sword") # Need this for _get_base_item_def
    item_uid = item_ent.uid

    # 1. Refine (First Step)
    result = crafting_system.refine(world, str(player_uid), str(item_uid), seed=1)

    assert result["success"] is True
    assert "new_affixes" in result
    assert affix_comp.pending_affixes is not None
    assert affix_comp.affixes == {"old": 5} # Should not change yet

    # 2. Confirm
    confirm_res = crafting_system.refine_confirm(world, str(player_uid), str(item_uid))

    assert confirm_res["success"] is True
    assert affix_comp.pending_affixes is None
    assert affix_comp.affixes != {"old": 5} # Should be updated
    assert "str" in affix_comp.affixes

def test_refine_discard(crafting_system, world):
    # Setup Entities
    from uuid import uuid4
    inv = InventoryComponent()
    inv.add_item("gold", 1000)
    player_ent = world.create_entity(inv)
    player_uid = player_ent.uid

    affix_comp = AffixComponent(affixes={"old": 5}, quality="common")
    item_ent = world.create_entity(affix_comp)
    item_ent.tags.add("item_id:sword")
    item_uid = item_ent.uid

    # 1. Refine
    crafting_system.refine(world, str(player_uid), str(item_uid), seed=1)
    assert affix_comp.pending_affixes is not None

    # 2. Discard
    discard_res = crafting_system.refine_discard(world, str(player_uid), str(item_uid))

    assert discard_res["success"] is True
    assert affix_comp.pending_affixes is None
    assert affix_comp.affixes == {"old": 5} # Should remain unchanged
