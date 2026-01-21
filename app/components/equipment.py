from typing import Dict, List, Optional, Any, Callable
from dataclasses import dataclass, field
from app.ecs.component import Component

@dataclass
class EquipmentComponent(Component):
    """
    Component for handling equipment slots.

    Attributes:
        slots (Dict[str, Optional[str]]): Maps slot_id (e.g., 'weapon', 'armor') to the entity_id
                                          (UUID) of the equipped item entity.
    """
    slots: Dict[str, Optional[str]] = field(default_factory=dict)

    def equip(self, slot_id: str, entity_id: str) -> Optional[str]:
        """
        Equips an item entity to a specific slot.

        Args:
            slot_id (str): The identifier of the equipment slot (e.g., "weapon").
            entity_id (str): The UUID of the item entity to equip.

        Returns:
            Optional[str]: The UUID of the previously equipped item entity, if any.
        """
        old_item = self.slots.get(slot_id)
        self.slots[slot_id] = entity_id
        return old_item

    def unequip(self, slot_id: str) -> Optional[str]:
        """
        Unequips an item from a specific slot.

        Args:
            slot_id (str): The identifier of the equipment slot.

        Returns:
            Optional[str]: The UUID of the unequipped item entity, if any.
        """
        old_item = self.slots.get(slot_id)
        self.slots[slot_id] = None
        return old_item

    def get_equipped(self, slot_id: str) -> Optional[str]:
        """
        Retrieves the UUID of the item equipped in a specific slot.

        Args:
            slot_id (str): The identifier of the equipment slot.

        Returns:
            Optional[str]: The UUID of the equipped item entity, or None if empty.
        """
        return self.slots.get(slot_id)

    def to_dict(self, serializer: Callable[[str], Dict[str, Any]] = None) -> Dict[str, Any]:
        """
        Custom serialization to include full entity data for equipped items.

        Args:
            serializer (Callable): Function that takes a UUID and returns serialized entity data.
                                   Provided by PersistenceSystem.
        """
        serialized_slots = {}
        for slot, uid in self.slots.items():
            if uid:
                if serializer:
                    serialized_slots[slot] = serializer(uid)
                else:
                    # Fallback if no serializer provided (e.g. shallow save?)
                    # Or maybe just store the UID? But we want deep save.
                    # If we just store UID, deserialization will fail to create the entity.
                    # We assume serializer is provided in deep save context.
                    serialized_slots[slot] = {"entity_id_ref": uid}
            else:
                serialized_slots[slot] = None

        return {"slots": serialized_slots}

    @classmethod
    def from_dict(cls, data: Dict[str, Any], entity_loader: Callable[[Dict[str, Any]], str] = None) -> 'EquipmentComponent':
        """
        Custom deserialization to restore entity structure.

        Args:
            data (Dict): The serialized data.
            entity_loader (Callable): Function that takes entity data dict and returns a new UUID.
                                      Provided by PersistenceSystem.
        """
        slots_data = data.get("slots", {})
        new_slots = {}

        for slot, item_data in slots_data.items():
            if item_data:
                if entity_loader and isinstance(item_data, dict) and "entity_id_ref" not in item_data:
                    # Deeply nested entity data
                    new_uid = entity_loader(item_data)
                    new_slots[slot] = new_uid
                elif isinstance(item_data, dict) and "entity_id_ref" in item_data:
                     # Shallow reference (legacy or fallback) - can't restore if not in world
                     # We just keep the reference (though it might be broken if IDs changed)
                     new_slots[slot] = item_data["entity_id_ref"]
                elif isinstance(item_data, str):
                    # Legacy: direct UUID string?
                    new_slots[slot] = item_data
            else:
                new_slots[slot] = None

        return cls(slots=new_slots)

@dataclass
class ItemEnhancementComponent(Component):
    """
    Component for item progression (Enhancement, Socketing).
    Attached to the Item Entity itself.

    Attributes:
        level (int): The enhancement level of the item.
        exp (int): Current experience points of the item (for future use).
        sockets (List[str]): List of Gem Item IDs (or Entity IDs) embedded in the item.
        max_sockets (int): Maximum number of sockets available on the item.
    """
    level: int = 0
    exp: int = 0  # For future use if exp based, currently we just do level + 1
    sockets: List[str] = field(default_factory=list)  # List of Gem Item IDs (or Gem Entity IDs?)
    # Requirements say "Socketing: Logic for embedding GemEntity into equipment slots."
    # So these should probably be Entity IDs of the Gems, or simpler Gem IDs if Gems are simple.
    # Plan mentioned "Socketing: Logic for embedding GemEntity into equipment slots."
    # Let's assume Gems are Entities or Item IDs.
    # If Gems have unique stats, they are Entities. If generic, Item IDs.
    # "Socketing: Logic for embedding GemEntity into equipment slots." -> GemEntity implies Entity.

    max_sockets: int = 0 # Can be set by config or quality

@dataclass
class AffixComponent(Component):
    """
    Component for Refined Affixes (Random attributes).
    Attached to the Item Entity.

    Attributes:
        affixes (Dict[str, float]): Dictionary mapping attribute IDs to their bonus values.
        quality (str): The quality tier of the affixes (e.g., "common", "rare", "epic", "legendary").
        pending_affixes (Optional[Dict[str, float]]): Temporary storage for refined affixes waiting for confirmation.
    """
    # Key: Attribute ID, Value: Value
    affixes: Dict[str, float] = field(default_factory=dict)
    quality: str = "common" # common, rare, epic, legendary
    pending_affixes: Optional[Dict[str, float]] = None
