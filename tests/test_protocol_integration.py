import pytest
import pytest_asyncio
import asyncio
import json
import time
import threading
import uvicorn
from app.main import app, game_controller
from app.database import db_manager
import os
import websockets.asyncio.client

# We need to override the database path for tests
TEST_DB = "test_protocol_real.db"

# Helper to run uvicorn in a thread
class UvicornThread(threading.Thread):
    def __init__(self, app, port):
        super().__init__()
        self.config = uvicorn.Config(app, host="127.0.0.1", port=port, log_level="critical", ws="wsproto")
        self.server = uvicorn.Server(self.config)
        self.daemon = True

    def run(self):
        self.server.run()

    def stop(self):
        self.server.should_exit = True

@pytest_asyncio.fixture(scope="module")
async def running_server():
    # Setup DB
    old_path = db_manager.db_path
    db_manager.db_path = TEST_DB
    if os.path.exists(TEST_DB):
        os.remove(TEST_DB)

    port = 8001
    url = f"ws://127.0.0.1:{port}"

    # Patch Broadcast Interval for Fast Testing
    print(f"[Test] Patching Interval. Controller ID: {id(game_controller)}")
    original_interval = game_controller.broadcast_interval
    game_controller.broadcast_interval = 0.1

    # Start Server
    # Note: uvicorn.run blocks, so we need a thread.
    server_thread = UvicornThread(app, port)
    server_thread.start()

    # Wait for server to be up (simple TCP check or just sleep)
    await asyncio.sleep(2.0)

    yield url

    # Teardown
    server_thread.stop()
    # Wait a bit for shutdown
    await asyncio.sleep(1.0)

    # Restore Interval
    game_controller.broadcast_interval = original_interval

    # Cleanup DB
    db_manager.db_path = old_path
    if os.path.exists(TEST_DB):
        os.remove(TEST_DB)

@pytest.mark.asyncio
async def test_websocket_protocol_flow(running_server):
    """
    Comprehensive test of the Client-Server Protocol using a real WebSocket client.
    """
    base_url = running_server
    user_id = 777
    ws_url = f"{base_url}/ws/{user_id}"

    print(f"\n[Test] Connecting to {ws_url}")

    async with websockets.asyncio.client.connect(ws_url) as websocket:
        # 1. CONNECT & WELCOME
        # ==========================================================
        print("[Test] Connected. Waiting for WELCOME...")
        data_str = await asyncio.wait_for(websocket.recv(), timeout=2.0)
        data = json.loads(data_str)
        print(f"[Client] Received: {data}")
        assert data["type"] == "WELCOME"
        assert "entity_id" in data
        assert "progression" in data

        # 2. STATE BROADCAST
        # ==========================================================
        print("[Test] Waiting for STATE_UPDATE...")
        # Server broadcasts every 1.0s. We wait up to 2.0s.
        got_state = False
        start_time = time.time()
        while time.time() - start_time < 3.0:
            try:
                data_str = await asyncio.wait_for(websocket.recv(), timeout=2.0)
                data = json.loads(data_str)
                # Ignore other messages
                if data["type"] == "STATE_UPDATE":
                    print(f"[Client] Received STATE_UPDATE: {data.keys()}")
                    assert "attributes" in data
                    assert "inventory" in data
                    assert "progression" in data
                    got_state = True
                    break
            except asyncio.TimeoutError:
                break

        assert got_state, "Did not receive STATE_UPDATE"

        # 3. COMMAND: SHOP_GET & SHOP_BUY
        # ==========================================================
        print("[Test] Sending SHOP_GET...")
        shop_get_cmd = {
            "type": "SHOP_GET",
            "shop_id": "shop_general"
        }
        await asyncio.sleep(0.1)
        await websocket.send(json.dumps(shop_get_cmd))

        while True:
            data_str = await asyncio.wait_for(websocket.recv(), timeout=2.0)
            data = json.loads(data_str)
            if data["type"] == "SHOP_DATA":
                print(f"[Client] SHOP_DATA: {data}")
                assert data["shop_id"] == "shop_general"
                assert len(data["items"]) > 0
                break

        print("[Test] Sending SHOP_BUY...")

        # We need to cheat and give the player gold.
        # Accessing the internal game_controller is risky across threads if not careful,
        # but since it's just updating ECS component in memory, it should be okay-ish for a test.
        # Alternatively, assume we have enough starting gold?
        # Default player might not have gold.

        # Let's cheat safely.
        entity = game_controller.user_entity_map.get(user_id)
        assert entity, "Entity not found on server"

        # Need to find the entity in the world
        from app.components.inventory_component import InventoryComponent
        inv = game_controller.world.get_component(entity.uid, InventoryComponent)
        inv.add_item("item_currency_gold", 5000)

        buy_cmd = {
            "type": "SHOP_BUY",
            "shop_id": "shop_general",
            "slot_index": 0,
            "count": 1
        }
        await websocket.send(json.dumps(buy_cmd))

        # Wait for result
        while True:
            data_str = await asyncio.wait_for(websocket.recv(), timeout=2.0)
            data = json.loads(data_str)
            if data["type"] == "SHOP_BUY_RESULT":
                print(f"[Client] SHOP_BUY_RESULT: {data}")
                assert data["success"] is True
                break

        # 4. COMMAND: AUCTION_LIST
        # ==========================================================
        print("[Test] Sending AUCTION_LIST...")
        # Find item we just bought (or anything other than gold)
        item_id = None
        for i in inv.items:
            if i["id"] != "item_currency_gold":
                item_id = i["id"]
                break

        # If we didn't get an item (maybe shop failed?), use a dummy ID.
        # But shop succeeded.
        assert item_id, "No item found to list"

        list_cmd = {
            "type": "AUCTION_LIST",
            "item_id": item_id,
            "count": 1,
            "price": 500,
            "is_bid": False
        }
        await websocket.send(json.dumps(list_cmd))

        listing_id = None
        while True:
            data_str = await asyncio.wait_for(websocket.recv(), timeout=2.0)
            data = json.loads(data_str)
            if data["type"] == "AUCTION_LIST_RESULT":
                print(f"[Client] AUCTION_LIST_RESULT: {data}")
                assert data["success"] is True
                listing_id = data["listing_id"]
                break

        # 5. COMMAND: AUCTION_GET_LISTINGS
        # ==========================================================
        print("[Test] Sending AUCTION_GET_LISTINGS...")
        get_cmd = {"type": "AUCTION_GET_LISTINGS"}
        await websocket.send(json.dumps(get_cmd))

        while True:
            data_str = await asyncio.wait_for(websocket.recv(), timeout=2.0)
            data = json.loads(data_str)
            if data["type"] == "AUCTION_LISTINGS":
                print(f"[Client] AUCTION_LISTINGS received with {len(data['listings'])} items")
                found = any(l["listing_id"] == listing_id for l in data["listings"])
                assert found, "Created listing not found"
                break

    print("[Test] Protocol Verification Complete.")
