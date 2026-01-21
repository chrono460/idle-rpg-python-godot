import logging
import time
from typing import Dict, Optional, Any
from app.ecs.system import System
from app.ecs.world import World
from app.ecs.entity import Entity
from app.components.inventory_component import InventoryComponent
from app.components.equipment import EquipmentComponent, ItemEnhancementComponent, AffixComponent
from app.components.attribute_component import AttributeComponent
from app.components.artifact_component import ArtifactComponent
from app.components.skill_book_component import SkillBookComponent
from app.models.config_models import GameConfig, ItemDefinition

logger = logging.getLogger(__name__)

class EquipmentSystem(System):
    """
    System responsible for handling Item Equip and Unequip actions.
    Manages the lifecycle of Equipment Entities (Inflation/Deflation).
    """

    def __init__(self, config: GameConfig):
        self.config = config
        self._item_map: Dict[str, ItemDefinition] = {i.id: i for i in config.items}

    def process(self, dt: float):
        """
        Process the system logic.

        Args:
            dt (float): Delta time.
        """
        # This system processes commands on demand, no periodic update needed currently.
        pass

    def equip_item(self, world: World, entity_uid: str, item_id: str, slot_id: Optional[str] = None) -> Dict[str, Any]:
        """
        Equips an item from inventory to a slot.
        1. Validates item exists in inventory.
        2. Validates slot compatibility.
        3. Removes from inventory.
        4. Inflates to Entity.
        5. Assigns to EquipmentComponent slot (swapping if needed).

        Args:
            world (World): The ECS world.
            entity_uid (str): The entity's UUID.
            item_id (str): The ID of the item to equip.
            slot_id (Optional[str], optional): The slot to equip to. Defaults to None.

        Returns:
            Dict[str, Any]: Result dictionary.
        """
        if not world.has_component(entity_uid, InventoryComponent):
            return {"success": False, "message": "No InventoryComponent"}

        if not world.has_component(entity_uid, EquipmentComponent):
            return {"success": False, "message": "No EquipmentComponent"}

        inv = world.get_component(entity_uid, InventoryComponent)
        eq_comp = world.get_component(entity_uid, EquipmentComponent)
        item_def = self._item_map.get(item_id)

        if not item_def:
             return {"success": False, "message": f"Unknown item_id: {item_id}"}

        # Verify item count > 0
        count = inv.get_item_count(item_id)
        if count <= 0:
             return {"success": False, "message": "Item not in inventory"}

        # Determine Slot
        target_slot = slot_id
        if not target_slot:
            target_slot = item_def.slot_type

        if not target_slot:
             return {"success": False, "message": "Item is not equipment (no slot_type)"}

        # Retrieve specific item data
        item_entry = None
        for i in inv.items:
            if i["id"] == item_id:
                item_entry = i
                break

        if not item_entry:
             return {"success": False, "message": "Item not found in inventory list"}

        # Remove 1 from inventory
        inv.remove_item(item_id, 1)

        # Inflate Item to Entity
        # We use item_entry['data'] for dynamic data
        new_entity = self._inflate_item_to_entity(world, item_def, item_entry.get("data", {}), owner_uid=entity_uid)

        # Equip to Slot
        old_entity_uid = eq_comp.equip(target_slot, new_entity.uid)

        # Handle Swap (Deflate old entity back to inventory)
        if old_entity_uid:
            success = self._deflate_entity_to_inventory(world, old_entity_uid, inv)
            if not success:
                # Revert if inventory full
                self._deflate_entity_to_inventory(world, new_entity.uid, inv)
                eq_comp.equip(target_slot, old_entity_uid)
                return {"success": False, "message": "Inventory full, cannot swap"}

        # Mark Attributes Dirty
        if world.has_component(entity_uid, AttributeComponent):
            world.get_component(entity_uid, AttributeComponent).mark_dirty()

        logger.info(f"Entity {entity_uid} equipped {item_id} to {target_slot}. EntityUID: {new_entity.uid}")
        return {"success": True, "message": "Equipped", "slot": target_slot, "entity_uid": str(new_entity.uid)}

    def unequip_item(self, world: World, entity_uid: str, slot_id: str) -> Dict[str, Any]:
        """
        Unequips an item from a slot.
        """
        if not world.has_component(entity_uid, EquipmentComponent):
             return {"success": False, "message": "No EquipmentComponent"}

        eq_comp = world.get_component(entity_uid, EquipmentComponent)
        equipped_uid = eq_comp.get_equipped(slot_id)

        if not equipped_uid:
             return {"success": False, "message": f"Slot {slot_id} is empty"}

        if not world.has_component(entity_uid, InventoryComponent):
             return {"success": False, "message": "No Inventory to hold item"}

        inv = world.get_component(entity_uid, InventoryComponent)

        # Unequip from slot first so it's detached
        eq_comp.unequip(slot_id)

        success = self._deflate_entity_to_inventory(world, equipped_uid, inv)

        if not success:
            # Revert unequip if failed (Inventory Full)
            eq_comp.equip(slot_id, equipped_uid)
            return {"success": False, "message": "Inventory Full"}

        # Mark Attributes Dirty
        if world.has_component(entity_uid, AttributeComponent):
            world.get_component(entity_uid, AttributeComponent).mark_dirty()

        return {"success": True, "message": "Unequipped", "slot": slot_id}

    def _inflate_item_to_entity(self, world: World, item_def: ItemDefinition, dynamic_data: Dict[str, Any], owner_uid: Optional[str] = None) -> Entity:
        """
        Creates a new Entity representing the equipped item.
        """
        components = []

        # 1. AttributeComponent (Base Stats)
        base_stats = getattr(item_def, "base_stats", {}).copy()
        components.append(AttributeComponent(base_values=base_stats))

        # 2. ItemEnhancementComponent
        enh_data = dynamic_data.get("enhancement", {})
        components.append(ItemEnhancementComponent(
            level=enh_data.get("level", 0),
            exp=enh_data.get("exp", 0),
            sockets=enh_data.get("sockets", []),
            max_sockets=item_def.max_sockets
        ))

        # 3. AffixComponent
        affix_data = dynamic_data.get("affixes", {})
        components.append(AffixComponent(
            affixes=affix_data.get("stats", {}), # Assuming structure
            quality=affix_data.get("quality", "common")
        ))

        # 4. ArtifactComponent
        artifact_data = dynamic_data.get("artifact", {})
        if not artifact_data and item_def.artifact_data:
            artifact_data = item_def.artifact_data

        if artifact_data:
            art_comp = ArtifactComponent.from_dict(artifact_data)
            if owner_uid:
                art_comp.owner_id = str(owner_uid)
            components.append(art_comp)

        # 5. SkillBookComponent (Phase 8)
        if item_def.skill_book_data:
            components.append(SkillBookComponent(
                tree_id=item_def.skill_book_data.tree_id,
                partial_bonus_pct=item_def.skill_book_data.partial_bonus_pct
            ))

        # Create Entity
        entity = world.create_entity(*components)

        # Tag it with Item ID for reference
        entity.tags.add(f"item_id:{item_def.id}")

        return entity

    def _deflate_entity_to_inventory(self, world: World, item_entity_uid: str, inventory: InventoryComponent) -> bool:
        """
        Converts an item entity back into a dictionary and adds it to inventory.
        """
        # Identify Item ID
        entity = world._entities.get(item_entity_uid)
        if not entity:
            logger.error(f"Trying to deflate non-existent entity {item_entity_uid}")
            return False

        item_id = None
        for tag in entity.tags:
            if tag.startswith("item_id:"):
                item_id = tag.split(":", 1)[1]
                break

        if not item_id:
            logger.error(f"Deflating entity {item_entity_uid} with no item_id tag")
            return False

        # Reconstruct Data
        data = {}

        if world.has_component(item_entity_uid, ItemEnhancementComponent):
            comp = world.get_component(item_entity_uid, ItemEnhancementComponent)
            data["enhancement"] = {
                "level": comp.level,
                "exp": comp.exp,
                "sockets": comp.sockets
            }

        if world.has_component(item_entity_uid, AffixComponent):
            comp = world.get_component(item_entity_uid, AffixComponent)
            data["affixes"] = {
                "stats": comp.affixes,
                "quality": comp.quality
            }

        if world.has_component(item_entity_uid, ArtifactComponent):
            comp = world.get_component(item_entity_uid, ArtifactComponent)
            data["artifact"] = comp.to_dict()

        # SkillBookComponent doesn't need data persistence usually (it's config derived),
        # unless we support modifying skill books dynamically. For now, it's config derived.

        # Add to Inventory
        success = inventory.add_item(item_id, 1, data)

        if success:
            world.delete_entity(item_entity_uid)
            return True
        else:
            logger.warning(f"Failed to add deflated item {item_id} to inventory (Full?)")
            return False

    def deflate_all_equipment(self, world: World, entity_uid: str) -> Dict[str, Any]:
        """
        Helper for Persistence.
        """
        if not world.has_component(entity_uid, EquipmentComponent):
            return {}

        eq_comp = world.get_component(entity_uid, EquipmentComponent)
        equipped_data = {}

        for slot, item_entity_uid in eq_comp.slots.items():
            if not item_entity_uid:
                continue

            entity = world._entities.get(item_entity_uid)
            if not entity: continue

            # Get Item ID
            item_id = None
            for tag in entity.tags:
                if tag.startswith("item_id:"):
                    item_id = tag.split(":", 1)[1]
                    break

            if not item_id: continue

            # Build Data
            data = {}
            if world.has_component(item_entity_uid, ItemEnhancementComponent):
                comp = world.get_component(item_entity_uid, ItemEnhancementComponent)
                data["enhancement"] = {"level": comp.level, "exp": comp.exp, "sockets": comp.sockets}

            if world.has_component(item_entity_uid, AffixComponent):
                comp = world.get_component(item_entity_uid, AffixComponent)
                data["affixes"] = {"stats": comp.affixes, "quality": comp.quality}

            if world.has_component(item_entity_uid, ArtifactComponent):
                comp = world.get_component(item_entity_uid, ArtifactComponent)
                data["artifact"] = comp.to_dict()

            equipped_data[slot] = {
                "id": item_id,
                "count": 1,
                "data": data,
                "entity_uid": str(item_entity_uid)
            }

        return equipped_data

    def inflate_all_equipment(self, world: World, entity_uid: str, equipment_data: Dict[str, Any]):
        """
        Helper for Loading.
        """
        if not equipment_data:
            return

        if not world.has_component(entity_uid, EquipmentComponent):
            world.add_component(entity_uid, EquipmentComponent())

        eq_comp = world.get_component(entity_uid, EquipmentComponent)

        for slot, item_schema in equipment_data.items():
            item_id = item_schema.get("id")
            item_data = item_schema.get("data", {})

            item_def = self._item_map.get(item_id)
            if not item_def:
                logger.warning(f"Skipping unknown item {item_id} in slot {slot}")
                continue

            # Inflate
            new_entity = self._inflate_item_to_entity(world, item_def, item_data, owner_uid=entity_uid)

            eq_comp.slots[slot] = new_entity.uid
            logger.info(f"Restored equipped item {item_id} to {slot} on {entity_uid}")
