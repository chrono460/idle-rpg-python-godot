import pytest
import time
from app.ecs.world import World
from app.components.inventory_component import InventoryComponent
from app.components.shop_history_component import ShopHistoryComponent
from app.systems.economy_system import EconomySystem
from app.models.config_models import GameConfig, ShopDefinition, InventoryGenerationPool, GenerationPoolEntry, ItemDefinition

@pytest.fixture
def economy_system():
    # Setup mock config
    static_shop = ShopDefinition(
        shop_id="shop_static",
        name="General Store",
        type="STATIC",
        currency_item="item_currency_gold",
        static_items=["item_a", "item_b"]
    )

    dynamic_shop = ShopDefinition(
        shop_id="shop_dynamic",
        name="Black Market",
        type="DYNAMIC",
        currency_item="item_currency_gold",
        generation_pool_id="pool_1",
        max_slots=3
    )

    pool = InventoryGenerationPool(
        pool_id="pool_1",
        entries=[
            GenerationPoolEntry(item_id="item_rare", weight=100, min_count=2, max_count=2) # Generate 2
        ]
    )

    items = [
        ItemDefinition(id="item_a", name="A", base_price=50),
        ItemDefinition(id="item_b", name="B", base_price=60),
        ItemDefinition(id="item_rare", name="Rare", base_price=1000),
        ItemDefinition(id="item_currency_gold", name="Gold", base_price=1)
    ]

    config = GameConfig(
        shops=[static_shop, dynamic_shop],
        generation_pools=[pool],
        items=items
    )

    return EconomySystem(config)

@pytest.fixture
def world():
    return World()

def test_static_shop_inventory(economy_system):
    inv = economy_system.get_shop_inventory("shop_static")
    assert len(inv) == 2
    assert inv[0]["id"] == "item_a"
    assert inv[0]["price"] == 50 # Base price check
    assert inv[1]["id"] == "item_b"
    assert inv[1]["price"] == 60

def test_dynamic_shop_deterministic(economy_system):
    # Same time -> Same items
    t1 = 1700000000.0 # specific timestamp
    inv1 = economy_system.get_shop_inventory("shop_dynamic", current_time=t1)

    inv2 = economy_system.get_shop_inventory("shop_dynamic", current_time=t1)

    assert len(inv1) == 3 # max_slots
    assert inv1 == inv2 # Deterministic check

    # Check Price (item_rare base 1000)
    assert inv1[0]["price"] == 1000

def test_buy_item_success(economy_system, world):
    entity = world.create_entity()
    uid = entity.uid

    # Setup inventory
    inv = InventoryComponent()
    inv.add_item("item_currency_gold", 500)
    world.add_component(uid, inv)

    # Setup history
    hist = ShopHistoryComponent()
    world.add_component(uid, hist)

    # Buy from static shop (price 50 * 1.0 = 50)
    res = economy_system.buy_item(world, uid, "shop_static", slot_index=0, count=1)

    assert res["success"] is True
    assert inv.get_item_count("item_currency_gold") == 450
    assert inv.get_item_count("item_a") == 1

def test_buy_item_insufficient_funds(economy_system, world):
    entity = world.create_entity()
    uid = entity.uid

    inv = InventoryComponent()
    inv.add_item("item_currency_gold", 40) # Price is 50
    world.add_component(uid, inv)

    res = economy_system.buy_item(world, uid, "shop_static", slot_index=0)

    assert res["success"] is False
    assert res["message"] == "Insufficient funds"
    assert inv.get_item_count("item_currency_gold") == 40

def test_buy_dynamic_stack_logic(economy_system, world):
    entity = world.create_entity()
    uid = entity.uid

    inv = InventoryComponent()
    inv.add_item("item_currency_gold", 5000)
    world.add_component(uid, inv)

    hist = ShopHistoryComponent()
    world.add_component(uid, hist)

    current_time = 10000.0

    # Pool generates 2 items per slot
    # 1. Buy 1
    res1 = economy_system.buy_item(world, uid, "shop_dynamic", slot_index=0, count=1, current_time=current_time)
    assert res1["success"] is True

    # 2. Buy 1 more (Total 2) -> Should Success
    res2 = economy_system.buy_item(world, uid, "shop_dynamic", slot_index=0, count=1, current_time=current_time)
    assert res2["success"] is True

    # 3. Buy 1 more (Total 3) -> Fail (Exceeds 2)
    res3 = economy_system.buy_item(world, uid, "shop_dynamic", slot_index=0, count=1, current_time=current_time)
    assert res3["success"] is False
    assert res3["message"] == "Out of stock"

def test_shop_daily_reset_logic(economy_system, world):
    entity = world.create_entity()
    uid = entity.uid

    inv = InventoryComponent()
    inv.add_item("item_currency_gold", 5000)
    world.add_component(uid, inv)

    hist = ShopHistoryComponent()
    world.add_component(uid, hist)

    t1 = 1700000000.0 # Day 1
    t2 = t1 + 86400.0 # Day 2 (exact +24h)

    # 1. Buy Item on Day 1 (Buy 2, exhausting stock)
    res1 = economy_system.buy_item(world, uid, "shop_dynamic", slot_index=0, count=2, current_time=t1)
    assert res1["success"] is True

    # 2. Buy Item on Day 2 (Slot 0 again, but it's a new day/item)
    # The history should have cleared
    res2 = economy_system.buy_item(world, uid, "shop_dynamic", slot_index=0, count=1, current_time=t2)
    assert res2["success"] is True

    # Check internal state explicitly to ensure cleanup happened
    state = hist.states["shop_dynamic"]
    assert state["purchases"]["0"] == 1
