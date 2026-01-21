import random
from typing import Dict, Optional, List, Any
from app.ecs.system import System
from app.ecs.world import World
from app.components.inventory_component import InventoryComponent
from app.components.equipment import EquipmentComponent, ItemEnhancementComponent, AffixComponent
from app.models.config_models import GameConfig, ItemDefinition
from app.utils.seeded_rng import SeededRNG

class EquipmentCraftingSystem(System):
    """
    System for handling Equipment Enhancement, Refining, and Socketing.
    """
    def __init__(self, config: GameConfig):
        self.config = config
        self.crafting_config = config.crafting
        self.affix_config = config.affixes
        # Map for quick lookups
        self._item_map = {i.id: i for i in config.items}

    def process(self, dt: float):
        """
        No active logic per tick for crafting. It's event driven.

        Args:
            dt (float): Delta time.
        """
        pass

    def _get_base_item_def(self, world: World, item_entity_id: str) -> Optional[ItemDefinition]:
        """
        Retrieves the ItemDefinition for an inflated equipment entity.

        Args:
            world (World): The ECS world.
            item_entity_id (str): The UUID of the item entity.

        Returns:
            Optional[ItemDefinition]: The item definition if found, else None.
        """
        # Ensure UUID
        from uuid import UUID
        try:
             uid = UUID(item_entity_id)
        except ValueError:
             return None

        entity = world._entities.get(uid)
        if not entity: return None

        # Look for "item_id:X" tag
        for tag in entity.tags:
            if tag.startswith("item_id:"):
                item_id = tag.split(":", 1)[1]
                return self._item_map.get(item_id)
        return None

    def enhance(self, world: World, player_id: str, item_entity_id: str) -> Dict[str, Any]:
        """
        Enhance an item's level.

        Args:
            world (World): The ECS world.
            player_id (str): The player's UUID.
            item_entity_id (str): The item entity's UUID.

        Returns:
            Dict[str, Any]: Result dictionary.
        """
        if not self.crafting_config:
            return {"success": False, "message": "Crafting disabled"}

        enh_config = self.crafting_config.enhancement

        # Validate Craftable
        item_def = self._get_base_item_def(world, item_entity_id)
        if not item_def:
             return {"success": False, "message": "Item definition not found"}

        if not item_def.craftable:
             return {"success": False, "message": "Item is not craftable"}

        # Get Components (Use UUIDs)
        from uuid import UUID
        player_uid = UUID(player_id)
        item_uid = UUID(item_entity_id)

        if not world.has_component(player_uid, InventoryComponent) or \
           not world.has_component(item_uid, ItemEnhancementComponent):
            return {"success": False, "message": "Missing components"}

        inv_comp = world.get_component(player_uid, InventoryComponent)
        enh_comp = world.get_component(item_uid, ItemEnhancementComponent)

        # Check Max Level
        if enh_comp.level >= enh_config.max_level:
            return {"success": False, "message": "Max level reached"}

        # Calculate Cost
        cost = 0
        try:
            cost = eval(enh_config.cost_formula, {"__builtins__": None}, {"level": enh_comp.level + 1})
        except:
            cost = (enh_comp.level + 1) * 10
        cost = int(cost)

        # Check Resources
        current_res = inv_comp.get_item_count(enh_config.resource_id)
        if current_res < cost:
            return {"success": False, "message": f"Insufficient {enh_config.resource_id}: {current_res}/{cost}"}

        # Consume Resources
        inv_comp.remove_item(enh_config.resource_id, cost)

        # Enhancement is 100% success for now
        enh_comp.level += 1

        return {
            "success": True,
            "message": f"Enhanced to +{enh_comp.level}",
            "new_level": enh_comp.level,
            "cost_paid": cost
        }

    def refine(self, world: World, player_id: str, item_entity_id: str, seed: int) -> Dict[str, Any]:
        """
        Reroll affixes on an item.

        Args:
            world (World): The ECS world.
            player_id (str): The player's UUID.
            item_entity_id (str): The item entity's UUID.
            seed (int): The RNG seed for deterministic results.

        Returns:
            Dict[str, Any]: Result dictionary.
        """
        if not self.crafting_config or not self.affix_config:
            return {"success": False, "message": "Refining disabled"}

        ref_config = self.crafting_config.refining

        # Validate Craftable
        item_def = self._get_base_item_def(world, item_entity_id)
        if not item_def or not item_def.craftable:
             return {"success": False, "message": "Item not craftable"}

        # Get Components
        from uuid import UUID
        player_uid = UUID(player_id)
        item_uid = UUID(item_entity_id)

        if not world.has_component(player_uid, InventoryComponent) or \
           not world.has_component(item_uid, AffixComponent):
            return {"success": False, "message": "Missing components (Item might have no affix slots)"}

        inv_comp = world.get_component(player_uid, InventoryComponent)
        affix_comp = world.get_component(item_uid, AffixComponent)

        # Cost
        if inv_comp.get_item_count(ref_config.resource_id) < ref_config.cost:
             return {"success": False, "message": "Insufficient resources"}

        inv_comp.remove_item(ref_config.resource_id, ref_config.cost)

        # RNG
        from app.utils.seeded_rng import SeededRNG
        rng = SeededRNG(seed)

        # Determine Quality Rule
        quality = affix_comp.quality
        rule = self.affix_config.quality_rules.get(quality)
        if not rule:
            return {"success": False, "message": f"No rule for quality {quality}"}

        # Select Groups based on weights
        groups = list(rule.group_weights.keys())
        weights = list(rule.group_weights.values())

        new_affixes = {}
        total_weight = sum(weights)

        for _ in range(rule.count):
            r = rng.uniform(0, total_weight)
            upto = 0
            group_id = groups[0]
            for i, w in enumerate(weights):
                if upto + w >= r:
                    group_id = groups[i]
                    break
                upto += w

            # Find Group Config
            group_def = next((g for g in self.affix_config.groups if g.id == group_id), None)
            if not group_def: continue

            # Pick Affix
            affix_def = rng.choice(group_def.affixes)

            # Roll Value
            val = rng.uniform(affix_def.min, affix_def.max)
            new_affixes[affix_def.attr_id] = val

        affix_comp.pending_affixes = new_affixes
        return {
            "success": True,
            "message": "Refined. Please confirm or discard.",
            "new_affixes": new_affixes,
            "old_affixes": affix_comp.affixes
        }

    def refine_confirm(self, world: World, player_id: str, item_entity_id: str) -> Dict[str, Any]:
        """
        Confirms pending refinement.
        """
        from uuid import UUID
        player_uid = UUID(player_id)
        item_uid = UUID(item_entity_id)

        if not world.has_component(item_uid, AffixComponent):
             return {"success": False, "message": "Item has no affixes"}

        affix_comp = world.get_component(item_uid, AffixComponent)
        if not affix_comp.pending_affixes:
             return {"success": False, "message": "No pending refinement"}

        affix_comp.affixes = affix_comp.pending_affixes
        affix_comp.pending_affixes = None

        return {"success": True, "message": "Refinement confirmed"}

    def refine_discard(self, world: World, player_id: str, item_entity_id: str) -> Dict[str, Any]:
        """
        Discards pending refinement.
        """
        from uuid import UUID
        player_uid = UUID(player_id)
        item_uid = UUID(item_entity_id)

        if not world.has_component(item_uid, AffixComponent):
             return {"success": False, "message": "Item has no affixes"}

        affix_comp = world.get_component(item_uid, AffixComponent)
        if not affix_comp.pending_affixes:
             return {"success": False, "message": "No pending refinement"}

        affix_comp.pending_affixes = None

        return {"success": True, "message": "Refinement discarded"}

    def socket(self, world: World, player_id: str, item_entity_id: str, gem_item_id: str) -> Dict[str, Any]:
        """
        Embed a gem into an item.

        Args:
            world (World): The ECS world.
            player_id (str): The player's UUID.
            item_entity_id (str): The item entity's UUID.
            gem_item_id (str): The ID of the gem item.

        Returns:
            Dict[str, Any]: Result dictionary.
        """
        if not self.crafting_config:
            return {"success": False, "message": "Crafting disabled"}

        sock_config = self.crafting_config.socketing

        # Validate Craftable
        item_def = self._get_base_item_def(world, item_entity_id)
        if not item_def or not item_def.craftable:
             return {"success": False, "message": "Item not craftable"}

        # Get Components
        from uuid import UUID
        player_uid = UUID(player_id)
        item_uid = UUID(item_entity_id)

        if not world.has_component(player_uid, InventoryComponent) or \
           not world.has_component(item_uid, ItemEnhancementComponent):
             return {"success": False, "message": "Missing components"}

        inv_comp = world.get_component(player_uid, InventoryComponent)
        enh_comp = world.get_component(item_uid, ItemEnhancementComponent)

        # Check Slots
        unlocked = 1 + (enh_comp.level // sock_config.unlock_level_interval)
        cap = min(unlocked, sock_config.max_sockets)
        if len(enh_comp.sockets) >= cap:
            return {"success": False, "message": "No open sockets available"}

        # Check Cost
        # Assuming socketing always costs gold for now, or add currency_id to config
        currency = sock_config.resource_id
        if inv_comp.get_item_count(currency) < sock_config.cost:
            return {"success": False, "message": f"Insufficient gold. Current gold: {inv_comp.get_item_count(currency)}  Required gold: {sock_config.cost}"}

        # Check Gem exists
        if inv_comp.get_item_count(gem_item_id) < 1:
            return {"success": False, "message": "Gem not in inventory"}

        inv_comp.remove_item(currency, sock_config.cost)
        inv_comp.remove_item(gem_item_id, 1)

        enh_comp.sockets.append(gem_item_id)
        return {"success": True, "message": "Socketed gem", "sockets": enh_comp.sockets}
