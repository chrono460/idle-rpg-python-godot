import pytest
from unittest.mock import MagicMock
from app.ecs.world import World
from app.ecs.event_bus import EventBus
from app.components.narrative_component import DialogueStateComponent
from app.systems.narrative_system import NarrativeSystem
from app.models.config_models import GameConfig
from app.models.narrative_models import DialogueDefinition, DialogueTrigger, DialogueStep

# Sample Config
@pytest.fixture
def mock_config():
    config = GameConfig()
    config.dialogues = [
        DialogueDefinition(
            id="test_dialogue_1",
            triggers=[DialogueTrigger(type="KILL_MONSTER", value="monster_slime")],
            steps=[DialogueStep(speaker_name="System", text="Hello")]
        )
    ]
    return config

def test_narrative_system_trigger(mock_config):
    world = World()
    world.event_bus = EventBus()

    system = NarrativeSystem(mock_config)
    world.add_system(system)
    system.initialize()

    # Create Entity
    entity = world.create_entity()
    # It doesn't have DialogueStateComponent yet, system should add it.

    # Mock Event Bus emit to capture the output event
    captured_events = []
    def capture(payload):
        captured_events.append(payload)

    world.event_bus.subscribe("DIALOGUE_EVENT", capture)

    # Emit Trigger Event
    world.event_bus.emit("KILL_MONSTER", {"entity_uid": entity.uid, "monster_id": "monster_slime"})

    # Verify
    assert len(captured_events) == 1
    assert captured_events[0]["dialogue_id"] == "test_dialogue_1"
    assert captured_events[0]["entity_uid"] == entity.uid

    # Verify Component State
    assert world.has_component(entity.uid, DialogueStateComponent)
    comp = world.get_component(entity.uid, DialogueStateComponent)
    assert "test_dialogue_1" in comp.seen_dialogues
    assert comp.active_dialogue == "test_dialogue_1"

def test_narrative_system_one_time(mock_config):
    world = World()
    world.event_bus = EventBus()
    system = NarrativeSystem(mock_config)
    world.add_system(system)
    system.initialize()

    entity = world.create_entity()

    captured_events = []
    world.event_bus.subscribe("DIALOGUE_EVENT", lambda p: captured_events.append(p))

    # First Trigger
    world.event_bus.emit("KILL_MONSTER", {"entity_uid": entity.uid, "monster_id": "monster_slime"})
    assert len(captured_events) == 1

    # Second Trigger (Should be ignored)
    world.event_bus.emit("KILL_MONSTER", {"entity_uid": entity.uid, "monster_id": "monster_slime"})
    assert len(captured_events) == 1

def test_narrative_system_enter_stage():
    # Setup Config
    config = GameConfig()
    config.dialogues = [
        DialogueDefinition(
            id="test_dungeon_intro",
            triggers=[DialogueTrigger(type="ENTER_STAGE", value="stage_1-1")],
            steps=[DialogueStep(speaker_name="Guide", text="Welcome to the dungeon.")]
        )
    ]

    world = World()
    world.event_bus = EventBus()
    system = NarrativeSystem(config)
    world.add_system(system)
    system.initialize()

    entity = world.create_entity()

    captured = []
    world.event_bus.subscribe("DIALOGUE_EVENT", lambda p: captured.append(p))

    # Emit ENTER_STAGE
    world.event_bus.emit("ENTER_STAGE", {"entity_uid": entity.uid, "stage_id": "stage_1-1"})

    assert len(captured) == 1
    assert captured[0]["dialogue_id"] == "test_dungeon_intro"
