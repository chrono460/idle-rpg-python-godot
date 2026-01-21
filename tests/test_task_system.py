import pytest
from app.ecs.world import World
from app.components.task_component import TaskTrackerComponent
from app.systems.task_system import TaskSystem
from app.models.config_models import TaskDefinition

def test_task_system():
    # Setup
    world = World()

    # Define tasks
    task_def = TaskDefinition(
        task_id="test_kill_slime",
        type="kill_monster",
        target_id="mob_slime",
        count=2,
        name="Test Kill Slime"
    )

    task_system = TaskSystem([task_def])
    world.add_system(task_system)
    task_system.initialize()

    # Create entity
    entity = world.create_entity(TaskTrackerComponent())

    # Assign task
    task_system.assign_task(entity.uid, "test_kill_slime")
    tracker = world.get_component(entity.uid, TaskTrackerComponent)
    assert "test_kill_slime" in tracker.active_tasks
    assert tracker.active_tasks["test_kill_slime"] == 0

    # Emit event (Kill 1)
    world.event_bus.emit("KILL_MONSTER", {"entity_uid": entity.uid, "monster_id": "mob_slime"})
    assert tracker.active_tasks["test_kill_slime"] == 1

    # Emit event (Kill 2) -> Should complete
    world.event_bus.emit("KILL_MONSTER", {"entity_uid": entity.uid, "monster_id": "mob_slime"})

    assert "test_kill_slime" not in tracker.active_tasks
    assert "test_kill_slime" in tracker.completed_tasks

if __name__ == "__main__":
    test_task_system()
