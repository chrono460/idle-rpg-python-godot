import pytest
from unittest.mock import MagicMock
from app.ecs.world import World
from app.ecs.event_bus import EventBus
from app.components.narrative_component import DialogueStateComponent
from app.components.inventory_component import InventoryComponent
from app.components.task_component import TaskTrackerComponent
from app.systems.narrative_system import NarrativeSystem
from app.models.config_models import GameConfig
from app.models.narrative_models import DialogueDefinition, DialogueTrigger, DialogueStep, DialogueOption, DialogueReward, DialogueAction

@pytest.fixture
def mock_config():
    config = GameConfig()
    config.dialogues = [
        DialogueDefinition(
            id="test_reward_dialogue",
            triggers=[],
            steps=[
                DialogueStep(
                    speaker_name="System",
                    text="Here is a reward.",
                    options=[
                        DialogueOption(
                            text="Take Gold",
                            rewards=DialogueReward(gold=100)
                        ),
                        DialogueOption(
                            text="Take Task",
                            actions=DialogueAction(start_tasks=["task_test_1"])
                        )
                    ]
                )
            ]
        )
    ]
    return config

def test_dialogue_choice_rewards(mock_config):
    world = World()
    world.event_bus = EventBus()
    system = NarrativeSystem(mock_config)
    world.add_system(system)
    system.initialize()

    entity = world.create_entity(InventoryComponent(), DialogueStateComponent())

    # Simulate Choice 0 (Gold)
    result = system.resolve_choice(entity.uid, "test_reward_dialogue", 0, 0)

    assert result["success"] is True
    assert result["rewards"]["gold"] == 100

    # Check Inventory
    inv = world.get_component(entity.uid, InventoryComponent)
    assert inv.get_item_count("item_currency_gold") == 100

def test_dialogue_choice_task(mock_config):
    world = World()
    world.event_bus = EventBus()
    system = NarrativeSystem(mock_config)
    world.add_system(system)
    system.initialize()

    entity = world.create_entity(TaskTrackerComponent(), DialogueStateComponent())

    # Capture ASSIGN_TASK event
    captured = []
    world.event_bus.subscribe("ASSIGN_TASK", lambda p: captured.append(p))

    # Simulate Choice 1 (Task)
    result = system.resolve_choice(entity.uid, "test_reward_dialogue", 0, 1)

    assert result["success"] is True

    # Verify Event Emitted
    assert len(captured) == 1
    assert captured[0]["task_id"] == "task_test_1"
    assert captured[0]["entity_uid"] == entity.uid
