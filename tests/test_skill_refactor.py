import pytest
from app.ecs.world import World
from app.ecs.entity import Entity
from app.components.skill_state_component import SkillStateComponent
from app.components.inventory_component import InventoryComponent
from app.components.attribute_component import AttributeComponent
from app.components.equipment import EquipmentComponent
from app.systems.skill_book_system import SkillBookSystem
from app.systems.attribute_system import AttributeCalculationSystem
from app.systems.equipment_system import EquipmentSystem
from app.models.config_models import GameConfig, SkillBookData, ItemDefinition
from app.models.skill_tree_models import SkillTreeDef, SkillNodeDef, SkillNodeType

@pytest.fixture
def mock_config():
    # Define a simple tree
    tree = SkillTreeDef(
        id="tree_fire",
        name="Fire Arts",
        nodes=[
            SkillNodeDef(
                id="node_fire_1",
                name="Fire Mastery I",
                type=SkillNodeType.PASSIVE,
                max_level=1,
                attributes={"attr_atk_phy": 10.0}
            ),
            SkillNodeDef(
                id="node_fire_active",
                name="Fireball Unlock",
                type=SkillNodeType.ACTIVE,
                max_level=1,
                unlock_skill_id="skill_fireball",
                parent_ids=["node_fire_1"]
            )
        ]
    )

    # Define a book item
    book = ItemDefinition(
        id="book_fire",
        name="Fire Book",
        type="equipment",
        slot_type="skill_book",
        skill_book_data=SkillBookData(tree_id="tree_fire", partial_bonus_pct=0.5)
    )

    config = GameConfig(
        skill_trees=[tree],
        items=[book],
        attributes=[],
        formulas=[],
        entities=[],
        tasks=[],
        progression=[]
    )
    return config

@pytest.fixture
def world(mock_config):
    w = World()
    return w

def test_inventory_ownership_tracking(world, mock_config):
    # Setup System
    sys = SkillBookSystem(mock_config)
    sys.world = world

    # Create Entity
    e = world.create_entity()

    # Add Components
    inv = InventoryComponent()
    skill = SkillStateComponent()
    world.add_component(e.uid, inv)
    world.add_component(e.uid, skill)

    # 1. Verify empty
    sys.process(0.1)
    assert len(skill.owned_books) == 0

    # 2. Add Book to Inventory
    inv.add_item("book_fire")

    sys.process(0.1)

    # 3. Verify Owned
    assert "tree_fire" in skill.owned_books

    # 4. Remove Book
    inv.remove_item("book_fire")
    sys.process(0.1)

    # 5. Verify Removed
    assert "tree_fire" not in skill.owned_books

def test_partial_bonus_application(world, mock_config):
    book_sys = SkillBookSystem(mock_config)
    book_sys.world = world

    attr_sys = AttributeCalculationSystem(mock_config)
    attr_sys.world = world

    e = world.create_entity()

    world.add_component(e.uid, InventoryComponent())
    world.add_component(e.uid, AttributeComponent())
    world.add_component(e.uid, EquipmentComponent())
    skill_comp = SkillStateComponent()
    # Pre-unlock the node to level 1
    skill_comp.tree_progress = {"tree_fire": {"node_fire_1": 1}}
    world.add_component(e.uid, skill_comp)

    # 1. No Book -> 0 Bonus
    book_sys.process(0.1) # Updates owned books
    attr_sys.process(0.1) # Updates attributes

    attr = world.get_component(e.uid, AttributeComponent)
    assert attr.get_value("attr_atk_phy") == 0.0

    # 2. Add Book to Inventory (Partial Bonus)
    inv = world.get_component(e.uid, InventoryComponent)
    inv.add_item("book_fire")

    book_sys.process(0.1)
    # BookSystem should calculate active_modifiers = 10 * 0.5 = 5.0
    assert skill_comp.active_modifiers.get("attr_atk_phy") == 5.0

    attr_sys.process(0.1)
    assert attr.get_value("attr_atk_phy") == 5.0

def test_active_skill_unlock(world, mock_config):
    sys = SkillBookSystem(mock_config)
    sys.world = world

    e = world.create_entity()

    inv = InventoryComponent()
    inv.add_item("book_fire")
    world.add_component(e.uid, inv)

    skill = SkillStateComponent()
    skill.tree_progress = {"tree_fire": {"node_fire_1": 1}} # Prereq met
    world.add_component(e.uid, skill)

    sys.process(0.1) # Sync ownership

    # Unlock Active Node
    sys.unlock_node(e, "node_fire_active")

    assert "skill_fireball" in skill.unlocked_skills

def test_assign_skill_slot(world, mock_config):
    sys = SkillBookSystem(mock_config)
    sys.world = world

    e = world.create_entity()

    world.add_component(e.uid, InventoryComponent())
    world.add_component(e.uid, EquipmentComponent())
    
    world.get_component(e.uid, InventoryComponent).add_item("book_fire")
    eq_sys = EquipmentSystem(mock_config)
    eq_sys.world = world
    eq_sys.equip_item(world, e.uid, "book_fire")
    
    skill = SkillStateComponent()
    skill.tree_progress = {"tree_fire": {"node_fire_active": 1}}
    skill.unlocked_skills.add("skill_fireball")
    world.add_component(e.uid, skill)

    sys.assign_skill_to_slot(e, 0, "skill_fireball")
    assert skill.skill_slots[0] == "skill_fireball"

    with pytest.raises(ValueError):
        sys.assign_skill_to_slot(e, 1, "skill_locked_mega_blast")
