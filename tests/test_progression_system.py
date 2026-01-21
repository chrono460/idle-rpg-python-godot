from typing import List
from app.ecs.system import System
from app.ecs.world import World
from app.components.progression_component import ProgressionComponent
from app.components.attribute_component import AttributeComponent
from app.components.inventory_component import InventoryComponent
from app.components.task_component import TaskTrackerComponent
from app.systems.progression_system import ProgressionSystem
from app.models.config_models import ProgressionConfig, ProgressionRequirements

def test_progression_system_simple_attribute():
    world = World()

    # Config
    stage1 = ProgressionConfig(
        stage_id="stage_1",
        name="Stage 1",
        next_stage_id="stage_2",
        requirements=ProgressionRequirements(attr_req={"attr_str": 10})
    )
    stage2 = ProgressionConfig(stage_id="stage_2", name="Stage 2")

    prog_system = ProgressionSystem([stage1, stage2])
    world.add_system(prog_system)

    # Entity
    entity = world.create_entity(
        ProgressionComponent(current_stage_id="stage_1"),
        AttributeComponent()
    )

    # Check Requirements (Should fail)
    success, reason = prog_system.attempt_breakthrough(entity.uid)
    assert not success
    assert "Attribute attr_str" in reason

    # Update Attributes
    attr_comp = world.get_component(entity.uid, AttributeComponent)
    attr_comp.final_values["attr_str"] = 15

    # Check Requirements (Should pass)
    success, reason = prog_system.attempt_breakthrough(entity.uid)
    assert success

    prog_comp = world.get_component(entity.uid, ProgressionComponent)
    assert prog_comp.current_stage_id == "stage_2"

def test_progression_system_resources_and_quest():
    world = World()

    # Config
    stage2 = ProgressionConfig(
        stage_id="stage_2",
        name="Stage 2",
        next_stage_id="stage_3",
        requirements=ProgressionRequirements(
            resource_cost={"item_stone": 2},
            quest_req="quest_1"
        )
    )
    stage3 = ProgressionConfig(stage_id="stage_3", name="Stage 3")

    prog_system = ProgressionSystem([stage2, stage3])
    world.add_system(prog_system)

    # Entity
    entity = world.create_entity(
        ProgressionComponent(current_stage_id="stage_2"),
        InventoryComponent(),
        TaskTrackerComponent()
    )

    # Fail: No Items, No Quest
    success, reason = prog_system.attempt_breakthrough(entity.uid)
    assert not success

    # Add Items
    inv_comp = world.get_component(entity.uid, InventoryComponent)
    inv_comp.add_item({"id": "item_stone"})
    inv_comp.add_item({"id": "item_stone"})

    # Fail: No Quest
    success, reason = prog_system.attempt_breakthrough(entity.uid)
    assert not success
    assert "Quest quest_1 not completed" in reason

    # Complete Quest
    task_comp = world.get_component(entity.uid, TaskTrackerComponent)
    task_comp.completed_tasks.add("quest_1")

    # Success
    success, reason = prog_system.attempt_breakthrough(entity.uid)
    assert success

    prog_comp = world.get_component(entity.uid, ProgressionComponent)
    assert prog_comp.current_stage_id == "stage_3"

    # Verify resources consumed
    assert len(inv_comp.items) == 0

if __name__ == "__main__":
    test_progression_system_simple_attribute()
    test_progression_system_resources_and_quest()
