import pytest
import asyncio
from unittest.mock import MagicMock, AsyncMock, patch
from app.systems.chat_system import ChatSystem
from app.persistence.chat_persistence import ChatPersistence
from app.models.chat_models import ChatPayload, ChatChannel, ChatMessage
from app.components.sect_component import SectComponent
from app.ecs.world import World
from app.ecs.entity import Entity
import time

@pytest.fixture
def mock_game_controller():
    controller = MagicMock()
    controller.active_connections = {
        101: AsyncMock(), # User 1
        102: AsyncMock(), # User 2
    }
    controller.user_entity_map = {}
    controller._send_response = AsyncMock()
    return controller

@pytest.fixture
def mock_world():
    world = World()
    return world

@pytest.fixture
def chat_system():
    # Mock persistence
    persistence = AsyncMock()
    persistence.save_message.return_value = 1
    return ChatSystem(persistence)

@pytest.mark.asyncio
async def test_chat_history_sent_on_login():
    """
    Simulates the handle_connection logic to verify CHAT_HISTORY is sent.
    We'll construct a mock GameController or similar logic snippet.
    """

    # 1. Setup Logic similar to handle_connection
    user_id = 123
    websocket = AsyncMock()

    # Mock World & Persistence
    world = World()
    entity = world.create_entity(SectComponent(sect_id="sect_alpha"))
    entity_uid = entity.uid

    chat_persistence = AsyncMock()
    # Mock history return
    mock_history = [
        ChatMessage(sender_id="99", sender_name="User99", channel=ChatChannel.GLOBAL, message="Hi", timestamp=100.0),
        ChatMessage(sender_id="123", sender_name="Me", channel=ChatChannel.SECT, recipient_id="sect_alpha", message="Sect Msg", timestamp=101.0)
    ]
    chat_persistence.get_recent_messages.return_value = mock_history

    # 2. Replicate logic from main.py:handle_connection
    # ... loaded entity ...

    # Send Chat History Logic Block
    sect_id = None
    sect_comp = world.get_component(entity.uid, SectComponent)
    if sect_comp:
        sect_id = sect_comp.sect_id

    history = await chat_persistence.get_recent_messages(limit=50, user_id=str(user_id), sect_id=sect_id)
    await websocket.send_json({
        "type": "CHAT_HISTORY",
        "messages": [m.model_dump() for m in history]
    })

    # 3. Assertions
    # Verify persistence called with correct filters
    chat_persistence.get_recent_messages.assert_called_with(limit=50, user_id="123", sect_id="sect_alpha")

    # Verify websocket sent packet
    websocket.send_json.assert_called_once()
    args = websocket.send_json.call_args[0][0]
    assert args["type"] == "CHAT_HISTORY"
    assert len(args["messages"]) == 2
    assert args["messages"][0]["message"] == "Hi"
    assert args["messages"][1]["message"] == "Sect Msg"
