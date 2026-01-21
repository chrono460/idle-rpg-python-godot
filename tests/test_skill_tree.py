import pytest
import time
from app.models.config_models import GameConfig, AttributeDef, FormulaDef, ItemDefinition, SkillBookData
from app.models.skill_tree_models import SkillTreeDef, SkillNodeDef, SkillNodeType
from app.components.skill_state_component import SkillStateComponent
from app.components.attribute_component import AttributeComponent
from app.components.inventory_component import InventoryComponent
from app.components.task_component import TaskTrackerComponent
from app.systems.skill_book_system import SkillBookSystem
from app.systems.attribute_system import AttributeCalculationSystem
from app.ecs.world import World
from app.config_loader import ConfigLoader

@pytest.fixture
def skill_tree_config():
    # Construct a config programmatically
    nodes = [
        SkillNodeDef(id="root", name="Root", type="passive", attributes={"str": 10}, cost={"gold": 100}),
        SkillNodeDef(id="child_a", name="Child A", type="passive", parent_ids=["root"], attributes={"hp": 50}, cost={"gold": 50}),
        SkillNodeDef(id="branch_fire", name="Fire", type="branch", parent_ids=["root"], mutually_exclusive_group="element", cost={"gold": 0}),
        SkillNodeDef(id="branch_water", name="Water", type="branch", parent_ids=["root"], mutually_exclusive_group="element", cost={"gold": 0}),
        SkillNodeDef(id="time_node", name="Time", type="passive", parent_ids=["root"], time_gate_seconds=1, attributes={"int": 5}),
        SkillNodeDef(id="active_node", name="Unlock Fireball", type="active", parent_ids=["branch_fire"], unlock_skill_id="fireball_skill", cost={"gold": 0}),
        SkillNodeDef(id="task_node", name="Challenge", type="passive", parent_ids=["root"], task_req="kill_boss", attributes={"str": 5}),
        SkillNodeDef(id="mechanic_node", name="Unlock Double Jump", type="mechanic", parent_ids=["root"], mechanic_id="double_jump", cost={"gold": 0})
    ]
    tree = SkillTreeDef(id="test_tree", name="Test Tree", nodes=nodes)

    # Book Item
    book = ItemDefinition(
        id="book_test",
        name="Test Book",
        type="equipment",
        slot_type="skill_book",
        skill_book_data=SkillBookData(tree_id="test_tree", partial_bonus_pct=0.1)
    )

    return GameConfig(
        attributes=[
            AttributeDef(id="str", type="primary", name="Strength", default=10),
            AttributeDef(id="int", type="primary", name="Intelligence", default=10),
            AttributeDef(id="hp", type="secondary", name="HP", default=100)
        ],
        formulas=[
            FormulaDef(target_attr="hp", expression="str * 10", dependencies=["str"])
        ],
        skill_trees=[tree],
        items=[book], # Add book
        entities=[]
    )

def test_unlock_root_success(skill_tree_config):
    world = World()
    system = SkillBookSystem(skill_tree_config)
    attr_system = AttributeCalculationSystem(skill_tree_config)
    world.add_system(system)
    world.add_system(attr_system)

    # Setup Entity with resources AND BOOK
    inv = InventoryComponent(capacity=100)
    inv.add_item("gold", 150)
    inv.add_item("book_test", 1) # Must own book

    attr = AttributeComponent(base_values={"str": 10})
    skill = SkillStateComponent()

    entity = world.create_entity(inv, attr, skill)

    # Sync ownership
    system.process(0)

    # Unlock Root (Cost 100)
    success = system.unlock_node(entity, "root")

    assert success is True
    # In SkillStateComponent, we check specific tree
    assert skill.is_unlocked("test_tree", "root")
    assert inv.get_item_count("gold") == 50

    # Verify attribute calculation (Partial Bonus 10% of 10 = 1.0)
    # Because book is in inventory (not equipped)
    attr_system.process(0)
    assert attr.modifiers["str"] == 1.0
    assert attr.final_values["str"] == 11.0 # 10 base + 1 mod

def test_unlock_failure_cost(skill_tree_config):
    world = World()
    system = SkillBookSystem(skill_tree_config)
    world.add_system(system)

    inv = InventoryComponent(capacity=100)
    inv.add_item("gold", 50)
    inv.add_item("book_test", 1)

    skill = SkillStateComponent()
    entity = world.create_entity(inv, skill)

    system.process(0)

    with pytest.raises(ValueError, match="Insufficient resources"):
        system.unlock_node(entity, "root")

def test_unlock_failure_dependency(skill_tree_config):
    world = World()
    system = SkillBookSystem(skill_tree_config)
    world.add_system(system)

    inv = InventoryComponent(capacity=100)
    inv.add_item("gold", 1000)
    inv.add_item("book_test", 1)

    skill = SkillStateComponent()
    entity = world.create_entity(inv, skill)

    system.process(0)

    # Try to unlock child before root
    with pytest.raises(ValueError, match="Prerequisite node root not unlocked"):
        system.unlock_node(entity, "child_a")

def test_mutual_exclusion(skill_tree_config):
    world = World()
    system = SkillBookSystem(skill_tree_config)
    world.add_system(system)

    inv = InventoryComponent(capacity=100)
    inv.add_item("gold", 1000)
    inv.add_item("book_test", 1)

    skill = SkillStateComponent()
    entity = world.create_entity(inv, skill)

    system.process(0)

    system.unlock_node(entity, "root")

    # Unlock Fire
    system.unlock_node(entity, "branch_fire")
    assert skill.is_unlocked("test_tree", "branch_fire")

    # Try to unlock Water (Same group)
    with pytest.raises(ValueError, match="Mutually exclusive node branch_fire already unlocked"):
        system.unlock_node(entity, "branch_water")

def test_time_gating(skill_tree_config):
    world = World()
    system = SkillBookSystem(skill_tree_config)
    world.add_system(system)

    inv = InventoryComponent(capacity=100)
    inv.add_item("gold", 1000)
    inv.add_item("book_test", 1)

    skill = SkillStateComponent()
    attr = AttributeComponent(base_values={"str": 10})
    entity = world.create_entity(inv, skill, attr)

    system.process(0)

    system.unlock_node(entity, "root")

    # Start time gate
    system.unlock_node(entity, "time_node")
    assert not skill.is_unlocked("test_tree", "time_node")
    assert "time_node" in skill.time_gate_starts

    # Process immediately (should not be done)
    system.process(0)
    assert not skill.is_unlocked("test_tree", "time_node")

    # Wait
    time.sleep(1.1)
    system.process(0)

    assert skill.is_unlocked("test_tree", "time_node")
    assert "time_node" not in skill.time_gate_starts

    # Check stats applied (Partial 10%)
    # Root (10) + Time (5) = 15. 10% = 1.5.
    # Note: SkillBookSystem updates modifiers. We check skill component cache.
    assert skill.active_modifiers.get("str", 0) == 1.0 # Root 10 * 0.1
    assert skill.active_modifiers.get("int", 0) == 0.5 # Time 5 * 0.1

def test_active_skill_unlock(skill_tree_config):
    world = World()
    system = SkillBookSystem(skill_tree_config)
    world.add_system(system)

    inv = InventoryComponent(capacity=100)
    inv.add_item("gold", 1000)
    inv.add_item("book_test", 1)

    skill = SkillStateComponent()
    entity = world.create_entity(inv, skill)

    system.process(0)

    system.unlock_node(entity, "root")
    system.unlock_node(entity, "branch_fire")
    system.unlock_node(entity, "active_node")

    assert "fireball_skill" in skill.unlocked_skills

def test_mechanic_unlock(skill_tree_config):
    world = World()
    system = SkillBookSystem(skill_tree_config)
    world.add_system(system)

    inv = InventoryComponent(capacity=100)
    inv.add_item("gold", 1000)
    inv.add_item("book_test", 1)

    skill = SkillStateComponent()
    entity = world.create_entity(inv, skill)

    system.process(0)

    system.unlock_node(entity, "root")
    system.unlock_node(entity, "mechanic_node")

    assert "double_jump" in skill.active_mechanics

def test_task_requirement(skill_tree_config):
    world = World()
    system = SkillBookSystem(skill_tree_config)
    world.add_system(system)

    inv = InventoryComponent(capacity=100)
    inv.add_item("gold", 1000)
    inv.add_item("book_test", 1)

    skill = SkillStateComponent()
    task = TaskTrackerComponent()
    entity = world.create_entity(inv, skill, task)

    system.process(0)

    system.unlock_node(entity, "root")

    # Try unlocking without task
    with pytest.raises(ValueError, match="Task kill_boss not completed"):
        system.unlock_node(entity, "task_node")

    # Complete task
    task.completed_tasks.add("kill_boss")

    # Try again
    system.unlock_node(entity, "task_node")
    assert skill.is_unlocked("test_tree", "task_node")
