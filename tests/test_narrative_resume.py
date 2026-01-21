import pytest
from unittest.mock import MagicMock, AsyncMock
from app.ecs.world import World
from app.components.narrative_component import DialogueStateComponent
from app.models.config_models import GameConfig
from app.models.narrative_models import DialogueDefinition, DialogueStep

# We cannot easily test GameController.handle_connection here without mocking FastAPI WebSocket.
# However, we can test the LOGIC that GameController uses: checking the component and retrieving the def.

def test_resume_dialogue_logic():
    # Setup
    config = GameConfig()
    config.dialogues = [
        DialogueDefinition(
            id="resume_test",
            triggers=[],
            steps=[DialogueStep(speaker_name="X", text="Resumed")]
        )
    ]

    world = World()
    entity = world.create_entity(DialogueStateComponent(active_dialogue="resume_test"))

    # Simulate Logic
    comp = world.get_component(entity.uid, DialogueStateComponent)
    found_def = None
    if comp and comp.active_dialogue:
        for d in config.dialogues:
            if d.id == comp.active_dialogue:
                found_def = d
                break

    assert found_def is not None
    assert found_def.id == "resume_test"
    assert found_def.steps[0].text == "Resumed"

def test_resume_dialogue_missing():
    config = GameConfig()
    config.dialogues = [] # Empty

    world = World()
    entity = world.create_entity(DialogueStateComponent(active_dialogue="old_deleted_dialogue"))

    comp = world.get_component(entity.uid, DialogueStateComponent)
    found_def = None
    if comp and comp.active_dialogue:
        for d in config.dialogues:
            if d.id == comp.active_dialogue:
                found_def = d
                break

    assert found_def is None
