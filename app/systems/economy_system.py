from typing import List, Dict, Any, Optional, Tuple
import random
import time
import hashlib
from dataclasses import dataclass, field
from app.ecs.system import System
from app.ecs.world import World
from app.components.inventory_component import InventoryComponent
from app.components.shop_history_component import ShopHistoryComponent
from app.models.config_models import GameConfig, ShopDefinition, InventoryGenerationPool, ItemDefinition
from app.models.persistence_models import ShopState, PlayerSaveSchema

class EconomySystem(System):
    """
    System to handle Shops, Currency, and Transactions.
    """
    def __init__(self, config: GameConfig):
        self.config = config
        self.shop_map: Dict[str, ShopDefinition] = {s.shop_id: s for s in config.shops}
        self.pool_map: Dict[str, InventoryGenerationPool] = {p.pool_id: p for p in config.generation_pools}
        self.item_map: Dict[str, ItemDefinition] = {i.id: i for i in config.items}

    def process(self, dt: float):
        """
        Economy logic that runs every tick.
        Currently, most economy actions are event-driven (Shop Buy, Auction),
        so this might be empty or used for refreshing shops if not time-based.

        Args:
            dt (float): Delta time.
        """
        pass

    def _get_item_price(self, item_id: str, markup: float) -> int:
        item_def = self.item_map.get(item_id)
        base = item_def.base_price if item_def else 100 # Fallback 100
        return int(base * markup)

    def get_shop_inventory(self, shop_id: str, player_seed_state: Optional[Tuple] = None, current_time: float = 0) -> List[Dict[str, Any]]:
        """
        Get the current inventory for a shop.
        For DYNAMIC shops, requires deterministic generation based on date/seed.

        Args:
            shop_id (str): The ID of the shop.
            player_seed_state (Optional[Tuple], optional): Unused legacy argument. Defaults to None.
            current_time (float, optional): The current timestamp. Defaults to 0.

        Returns:
            List[Dict[str, Any]]: A list of items: [{'id': 'item_x', 'count': 1, 'price': 100, 'slot_index': 0}, ...]
        """
        shop = self.shop_map.get(shop_id)
        if not shop:
            return []

        inventory = []

        if shop.type == "STATIC":
            for idx, item_id in enumerate(shop.static_items):
                price = self._get_item_price(item_id, shop.markup)

                inventory.append({
                    "id": item_id,
                    "count": 1,
                    "price": price,
                    "slot_index": idx,
                    "currency": shop.currency_item
                })

        elif shop.type == "DYNAMIC":
            # Deterministic Generation
            # Seed = hash(server_date_str + shop_id)
            date_str = time.strftime("%Y-%m-%d", time.gmtime(current_time))
            seed_str = f"{date_str}_{shop_id}"

            # Create a localized random instance
            seed_int = int(hashlib.sha256(seed_str.encode('utf-8')).hexdigest(), 16)
            rng = random.Random(seed_int)

            pool = self.pool_map.get(shop.generation_pool_id)
            if pool:
                for idx in range(shop.max_slots):
                    item = self._pick_from_pool(pool, rng)
                    if item:
                         price = self._get_item_price(item['id'], shop.markup)
                         inventory.append({
                             "id": item['id'],
                             "count": item['count'],
                             "price": price,
                             "slot_index": idx,
                             "currency": shop.currency_item
                         })

        return inventory

    def _pick_from_pool(self, pool: InventoryGenerationPool, rng: random.Random) -> Optional[Dict[str, Any]]:
        """
        Pick an item from the pool based on weights using the provided RNG.
        """
        if not pool.entries:
            return None

        total_weight = sum(e.weight for e in pool.entries)
        r = rng.randint(1, total_weight)

        current = 0
        for entry in pool.entries:
            current += entry.weight
            if r <= current:
                count = rng.randint(entry.min_count, entry.max_count)
                return {"id": entry.item_id, "count": count}

        return None

    def buy_item(self, world: World, entity_id: str, shop_id: str, slot_index: int, count: int = 1, current_time: float = 0) -> Dict[str, Any]:
        """
        Process a purchase transaction.

        Args:
            world (World): The ECS world.
            entity_id (str): The buyer's entity UUID.
            shop_id (str): The shop ID.
            slot_index (int): The index of the item slot.
            count (int, optional): The quantity to buy. Defaults to 1.
            current_time (float, optional): The current timestamp. Defaults to 0.

        Returns:
            Dict[str, Any]: Result dictionary {"success": bool, "message": str}.
        """
        shop = self.shop_map.get(shop_id)
        if not shop:
            return {"success": False, "message": "Shop not found"}

        inventory_comp = world.get_component(entity_id, InventoryComponent)
        if not inventory_comp:
            return {"success": False, "message": "Inventory not found"}

        # 1. Get Shop Inventory
        shop_items = self.get_shop_inventory(shop_id, current_time=current_time)

        target_item = None
        for item in shop_items:
            if item["slot_index"] == slot_index:
                target_item = item
                break

        if not target_item:
            return {"success": False, "message": "Item not found in shop"}

        # 2. Check Stock via ShopHistoryComponent
        shop_history = None
        try:
             shop_history = world.get_component(entity_id, ShopHistoryComponent)
        except:
             pass

        if shop.type == "DYNAMIC" and shop_history:
             purchased_so_far = shop_history.get_purchased_count(shop_id, slot_index, current_time, shop.refresh_rule)
             available_stock = target_item["count"]

             if purchased_so_far + count > available_stock:
                 return {"success": False, "message": "Out of stock"}

        # 3. Calculate Cost
        total_cost = target_item["price"] * count
        currency = shop.currency_item

        # 4. Check Affordability
        if inventory_comp.get_item_count(currency) < total_cost:
            return {"success": False, "message": "Insufficient funds"}

        # 5. Check Inventory Space (Simplified)
        if len(inventory_comp.items) >= inventory_comp.capacity:
             # Just a basic check.
             # Real check needs to see if we can stack.
             pass

        # 6. Execute Transaction
        if not inventory_comp.remove_item(currency, total_cost):
             return {"success": False, "message": "Insufficient funds"}

        success = inventory_comp.add_item({"id": target_item["id"], "count": count})

        if not success:
            inventory_comp.add_item(currency, total_cost)
            return {"success": False, "message": "Inventory full"}

        # 7. Update History
        if shop_history:
            shop_history.record_purchase(shop_id, slot_index, count, current_time, shop.refresh_rule)

        # 8. Emit Event
        if hasattr(world, 'event_bus'):
            world.event_bus.emit("COLLECT_ITEM", {
                "entity_uid": entity_id,
                "item_id": target_item["id"],
                "count": count,
                "source": "shop"
            })

        return {"success": True, "message": "Purchase successful", "item": target_item["id"]}
