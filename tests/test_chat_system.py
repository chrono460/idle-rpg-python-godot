import pytest
import asyncio
from unittest.mock import MagicMock, AsyncMock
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
    # Mock persistence to avoid real DB calls in unit test (or use real DB with temporary file)
    # Using real DB is better for integration test, but here we test logic.
    # Let's mock persistence for speed and isolation.
    persistence = AsyncMock()
    persistence.save_message.return_value = 1
    return ChatSystem(persistence)

@pytest.mark.asyncio
async def test_global_chat_broadcast(chat_system, mock_game_controller, mock_world):
    user_id = 101
    entity_uid = "ent_101"
    mock_game_controller.user_entity_map[101] = MagicMock(uid=entity_uid)

    payload = {"channel": "GLOBAL", "message": "Hello World"}

    await chat_system.process_chat_command(user_id, entity_uid, payload, mock_world, mock_game_controller)

    # Verify persistence called
    chat_system.persistence.save_message.assert_called_once()
    saved_msg = chat_system.persistence.save_message.call_args[0][0]
    assert saved_msg.message == "Hello World"
    assert saved_msg.channel == ChatChannel.GLOBAL
    assert saved_msg.sender_id == "101"

    # Verify broadcast to all
    assert mock_game_controller.active_connections[101].send_json.called
    assert mock_game_controller.active_connections[102].send_json.called

@pytest.mark.asyncio
async def test_dm_chat(chat_system, mock_game_controller, mock_world):
    user_id = 101
    entity_uid = "ent_101"
    target_id = 102
    mock_game_controller.user_entity_map[101] = MagicMock(uid=entity_uid)

    payload = {"channel": "DM", "message": "Secret", "recipient_id": str(target_id)}

    await chat_system.process_chat_command(user_id, entity_uid, payload, mock_world, mock_game_controller)

    # Verify broadcast
    # Sender should receive
    assert mock_game_controller.active_connections[101].send_json.called
    # Recipient should receive
    assert mock_game_controller.active_connections[102].send_json.called

    # Check payload
    args, _ = mock_game_controller.active_connections[102].send_json.call_args
    sent_packet = args[0]
    assert sent_packet["type"] == "CHAT_MESSAGE"
    assert sent_packet["message"]["message"] == "Secret"

@pytest.mark.asyncio
async def test_sect_chat(chat_system, mock_game_controller, mock_world):
    user_id = 101
    entity_uid_1 = "ent_101"

    user_id_2 = 102
    entity_uid_2 = "ent_102"

    # Setup Entities with SectComponent
    ent1 = mock_world.create_entity(SectComponent(sect_id="sect_A"))
    # Re-map uid to our test variables for clarity (World assigns random UUIDs)
    # Actually simpler to just use the created entity
    mock_game_controller.user_entity_map[101] = ent1

    ent2 = mock_world.create_entity(SectComponent(sect_id="sect_A"))
    mock_game_controller.user_entity_map[102] = ent2

    # User 3 not in sect
    mock_game_controller.active_connections[103] = AsyncMock()
    ent3 = mock_world.create_entity(SectComponent(sect_id=None))
    mock_game_controller.user_entity_map[103] = ent3

    payload = {"channel": "SECT", "message": "Sect Only"}

    await chat_system.process_chat_command(user_id, ent1.uid, payload, mock_world, mock_game_controller)

    # Verify broadcast
    # 101 and 102 should receive
    assert mock_game_controller.active_connections[101].send_json.called
    assert mock_game_controller.active_connections[102].send_json.called
    # 103 should NOT receive
    assert not mock_game_controller.active_connections[103].send_json.called

@pytest.mark.asyncio
async def test_admin_announce(chat_system, mock_game_controller, mock_world):
    user_id = 101
    entity_uid = "ent_101"

    payload = {"channel": "GLOBAL", "message": "/announce Server Restart"}

    await chat_system.process_chat_command(user_id, entity_uid, payload, mock_world, mock_game_controller)

    # Verify System Message created
    # The original call to save_message might happen if logic falls through, OR handle_admin returns True and stops it.
    # In my impl, handle_admin returns True.

    # Check persistence call for SYSTEM message
    saved_msg = chat_system.persistence.save_message.call_args[0][0]
    assert saved_msg.channel == ChatChannel.SYSTEM
    assert saved_msg.message == "Server Restart"
    assert saved_msg.sender_name == "SYSTEM"
