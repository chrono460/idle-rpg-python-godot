import pytest
import asyncio
from app.ecs.world import World
from app.ecs.entity import Entity
from app.components.inventory_component import InventoryComponent
from app.main import GameController

@pytest.mark.asyncio
async def test_inventory_discard_command():
    # Setup
    controller = GameController()

    # Create a mock player entity
    # Use config loader to get valid items if needed, or just manual
    entity = controller.world.create_entity(InventoryComponent())

    # Manually inject into controller maps
    user_id = 999
    controller.user_entity_map[user_id] = entity

    # Add items to inventory
    inv = controller.world.get_component(entity.uid, InventoryComponent)
    inv.add_item("test_item", 10)
    assert inv.get_item_count("test_item") == 10

    # Mock Websocket handling by intercepting _send_response
    # Since we can't easily mock the websocket object without valid connection,
    # we can check the state change directly, or subclass/monkeypatch _send_response.

    responses = []
    async def mock_send_response(uid, msg_type, payload):
        responses.append((msg_type, payload))

    controller._send_response = mock_send_response

    # Test 1: Discard partial amount
    cmd = {
        "type": "INVENTORY_DISCARD",
        "item_id": "test_item",
        "count": 3
    }
    await controller.handle_command(user_id, cmd)

    assert inv.get_item_count("test_item") == 7
    assert len(responses) == 1
    assert responses[0][0] == "INVENTORY_DISCARD_RESULT"
    assert responses[0][1]["success"] is True
    assert responses[0][1]["remaining"] == 7

    # Test 2: Discard more than available
    cmd_fail = {
        "type": "INVENTORY_DISCARD",
        "item_id": "test_item",
        "count": 100
    }
    await controller.handle_command(user_id, cmd_fail)

    assert inv.get_item_count("test_item") == 7 # Should not change
    assert len(responses) == 2
    assert responses[1][1]["success"] is False

    # Test 3: Discard exact remainder
    cmd_all = {
        "type": "INVENTORY_DISCARD",
        "item_id": "test_item",
        "count": 7
    }
    await controller.handle_command(user_id, cmd_all)

    assert inv.get_item_count("test_item") == 0
    assert responses[2][1]["success"] is True
    assert responses[2][1]["remaining"] == 0
