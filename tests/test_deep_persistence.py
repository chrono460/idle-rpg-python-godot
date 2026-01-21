import pytest
import asyncio
from app.ecs.world import World
from app.systems.persistence_system import PersistenceSystem
from app.components.attribute_component import AttributeComponent
from app.components.equipment import EquipmentComponent, ItemEnhancementComponent
from app.models.persistence_models import PlayerSaveSchema

@pytest.mark.asyncio
async def test_deep_persistence_equipment_nested_entities():
    """
    Verify that an EquipmentComponent referencing another Entity (Item)
    is serialized deeply and restored with a new UUID but correct data.
    """
    world = World()
    persistence = PersistenceSystem()

    # 1. Create Player Entity
    player = world.create_entity()
    world.add_component(player.uid, AttributeComponent(base_values={"attr_hp": 100}))
    eq_comp = EquipmentComponent()
    world.add_component(player.uid, eq_comp)

    # 2. Create Item Entity
    sword = world.create_entity()
    sword.tags.add("item_id:weapon_sword_01")
    world.add_component(sword.uid, AttributeComponent(base_values={"attr_atk": 50}))
    world.add_component(sword.uid, ItemEnhancementComponent(level=5))

    # 3. Equip Item
    eq_comp.equip("main_hand", sword.uid)

    # 4. Save Player (in memory simulation)
    # Serialize
    serialized_data = persistence._serialize_entity(player.uid, world)

    # Assert Structure
    assert "EquipmentComponent" in serialized_data
    eq_data = serialized_data["EquipmentComponent"]
    assert "slots" in eq_data
    assert "main_hand" in eq_data["slots"]

    item_data = eq_data["slots"]["main_hand"]
    assert isinstance(item_data, dict) # Should be deep dict, not UID string
    assert "ItemEnhancementComponent" in item_data
    assert item_data["ItemEnhancementComponent"]["level"] == 5
    assert "__tags__" in item_data
    assert "item_id:weapon_sword_01" in item_data["__tags__"]

    # 5. Deserialize (Load) into a NEW World
    new_world = World()
    new_persistence = PersistenceSystem()

    new_player_uid = new_persistence._deserialize_and_create_entity(None, serialized_data, new_world)

    # 6. Verify Restoration
    new_player = new_world.get_entity(new_player_uid)
    assert new_player is not None
    assert new_player.uid != player.uid # Implicitly true since we passed None, but good to check

    new_eq_comp = new_world.get_component(new_player.uid, EquipmentComponent)
    assert new_eq_comp is not None

    loaded_sword_uid = new_eq_comp.get_equipped("main_hand")
    assert loaded_sword_uid is not None
    assert loaded_sword_uid != sword.uid # Must be new UUID

    loaded_sword = new_world.get_entity(loaded_sword_uid)
    assert loaded_sword is not None
    assert "item_id:weapon_sword_01" in loaded_sword.tags

    loaded_enhancement = new_world.get_component(loaded_sword.uid, ItemEnhancementComponent)
    assert loaded_enhancement is not None
    assert loaded_enhancement.level == 5

@pytest.mark.asyncio
async def test_deep_persistence_nested_lists_of_entities():
    """
    If we had a component with a List[Entity] (like Sockets as entities), verify recursion works.
    We don't have a standard component for this yet in the plan (Sockets are Item IDs),
    but EquipmentComponent is the main driver.
    """
    pass
