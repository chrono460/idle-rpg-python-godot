import pytest
import pytest_asyncio
import asyncio
import os
import aiosqlite
import time
import json
from app.ecs.world import World
from app.components.inventory_component import InventoryComponent
from app.models.config_models import GameConfig, AuctionConfig
from app.models.persistence_models import AuctionListingSchema, PlayerSaveSchema, ItemSchema
from app.persistence.auction_persistence import AuctionPersistence
from app.systems.auction_system import AuctionSystem
from app.database import db_manager

TEST_DB = "test_auction.db"

@pytest_asyncio.fixture
async def auction_setup():
    if os.path.exists(TEST_DB):
        os.remove(TEST_DB)

    # Override global DB path
    old_path = db_manager.db_path
    db_manager.db_path = TEST_DB
    await db_manager.init_tables()

    config = GameConfig() # Defaults
    config.auction = AuctionConfig(
        listing_fee=10,
        transaction_tax_rate=0.10, # 10%
        listing_duration_hours=1
    )

    persistence = AuctionPersistence()
    system = AuctionSystem(config, persistence)

    yield system

    await db_manager.close()
    if os.path.exists(TEST_DB):
        os.remove(TEST_DB)
    db_manager.db_path = old_path

@pytest.fixture
def world():
    return World()

@pytest.mark.asyncio
async def test_listing_creation(auction_setup, world):
    system = auction_setup

    # Setup Seller
    seller_entity = world.create_entity()
    seller_inv = InventoryComponent()
    seller_inv.add_item("sword", 1)
    seller_inv.add_item("item_currency_gold", 100) # For fee
    world.add_component(seller_entity.uid, seller_inv)

    # Execute
    result = await system.list_item(world, "seller_1", seller_entity.uid, "sword", 1, 500, False)

    assert result["success"] is True
    listing_id = result["listing_id"]

    # Check DB
    listing = await system.persistence.get_listing(listing_id)
    assert listing is not None
    assert listing.price == 500
    assert listing.seller_id == "seller_1"

    # Check Inventory (Item removed, Fee removed)
    assert seller_inv.get_item_count("sword") == 0
    assert seller_inv.get_item_count("item_currency_gold") == 90 # 100 - 10 fee

@pytest.mark.asyncio
async def test_buy_now(auction_setup, world):
    system = auction_setup

    # Setup Listing directly in DB
    listing_id = "test_listing"
    listing = AuctionListingSchema(
        listing_id=listing_id, seller_id="seller_1", item_id="sword", item_count=1,
        currency="item_currency_gold", price=200, is_bid=False,
        created_at=time.time(), expires_at=time.time()+3600
    )
    await system.persistence.create_listing(listing)

    # Setup Buyer
    buyer_entity = world.create_entity()
    buyer_inv = InventoryComponent()
    buyer_inv.add_item("item_currency_gold", 300)
    world.add_component(buyer_entity.uid, buyer_inv)

    # Setup Seller (Offline)
    # We must insert a valid PlayerSaveSchema JSON
    valid_save = PlayerSaveSchema(
        user_id="seller_1",
        data={}, # Empty ECS data
        timestamp=time.time(),
        inventory=[]
    )
    conn = await db_manager.get_connection()
    await conn.execute("INSERT INTO player_saves (user_id, data, timestamp) VALUES (?, ?, ?)",
                       ("seller_1", valid_save.model_dump_json(), time.time()))
    await conn.commit()

    # Execute Buy
    result = await system.buy_now(world, "buyer_1", buyer_entity.uid, listing_id)
    assert result["success"] is True

    # Check Buyer Inv
    assert buyer_inv.get_item_count("sword") == 1
    assert buyer_inv.get_item_count("item_currency_gold") == 100 # 300 - 200

    # Check Seller Payout (DB)
    # Tax is 10% of 200 = 20. Net = 180.
    cursor = await conn.execute("SELECT data FROM player_saves WHERE user_id = ?", ("seller_1",))
    row = await cursor.fetchone()

    data = json.loads(row[0])
    # Inventory should have gold 180
    gold_found = False
    for item in data["inventory"]:
        if item["id"] == "item_currency_gold":
            assert item["count"] == 180
            gold_found = True
    assert gold_found

@pytest.mark.asyncio
async def test_race_condition_double_buy(auction_setup, world):
    system = auction_setup

    # Setup Listing
    listing_id = "race_listing"
    listing = AuctionListingSchema(
        listing_id=listing_id, seller_id="seller_1", item_id="sword", item_count=1,
        currency="item_currency_gold", price=100, is_bid=False,
        created_at=time.time(), expires_at=time.time()+3600
    )
    await system.persistence.create_listing(listing)

    # Setup Two Buyers
    buyer1 = world.create_entity()
    inv1 = InventoryComponent()
    inv1.add_item("item_currency_gold", 200)
    world.add_component(buyer1.uid, inv1)

    buyer2 = world.create_entity()
    inv2 = InventoryComponent()
    inv2.add_item("item_currency_gold", 200)
    world.add_component(buyer2.uid, inv2)

    # Setup Seller DB
    valid_save = PlayerSaveSchema(
        user_id="seller_1",
        data={},
        timestamp=time.time(),
        inventory=[]
    )
    conn = await db_manager.get_connection()
    await conn.execute("INSERT INTO player_saves (user_id, data, timestamp) VALUES (?, ?, ?)",
                       ("seller_1", valid_save.model_dump_json(), time.time()))
    await conn.commit()

    # Execute Concurrent Buys
    task1 = system.buy_now(world, "buyer_1", buyer1.uid, listing_id)
    task2 = system.buy_now(world, "buyer_2", buyer2.uid, listing_id)

    results = await asyncio.gather(task1, task2)

    success_count = sum(1 for r in results if r["success"])
    fail_count = sum(1 for r in results if not r["success"])

    assert success_count == 1
    assert fail_count == 1

    # Verify Winner got item
    if results[0]["success"]:
        assert inv1.get_item_count("sword") == 1
        assert inv2.get_item_count("sword") == 0
    else:
        assert inv1.get_item_count("sword") == 0
        assert inv2.get_item_count("sword") == 1
