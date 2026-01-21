import time
from typing import Dict, Any, List
from app.ecs.world import World
from app.components.attribute_component import AttributeComponent
from app.components.inventory_component import InventoryComponent
from app.components.progression_component import ProgressionComponent
from app.systems.progression_system import ProgressionSystem
from app.models.persistence_models import OfflineConfig

class OfflineProgressionSystem:
    def __init__(self, config: OfflineConfig):
        self.config = config

    def calculate_gains(self, last_timestamp: float, current_timestamp: float, entity_uid: str, world: World) -> Dict[str, float]:
        """
        Calculate the offline gains based on time difference.

        Args:
            last_timestamp (float): The legacy timestamp from save file (for Gold/Resources).
            current_timestamp (float): Current server time.
            entity_uid (str): ID of the entity.
            world (World): The ECS world to access components and systems.

        Returns:
            Dict[str, float]: A dictionary of {resource_id: amount}.
        """
        gains = {}

        # 1. Generic Resource Gains (e.g. Gold) - Uses Save File Timestamp
        delta_time = current_timestamp - last_timestamp
        if delta_time > 0:
            effective_time = min(delta_time, self.config.max_offline_time)
            gold_gain = effective_time * self.config.base_rate
            if gold_gain > 0:
                gains[self.config.resource_id] = gold_gain

        # 2. SP Gains - Uses ProgressionComponent.last_tick
        if world.has_component(entity_uid, ProgressionComponent):
            prog_comp = world.get_component(entity_uid, ProgressionComponent)
            if prog_comp.last_tick > 0:
                sp_delta = current_timestamp - prog_comp.last_tick

                if sp_delta > 0:
                    sp_effective_time = min(sp_delta, self.config.max_offline_time)

                    # Find ProgressionSystem to calculate rate
                    # In ECS, systems are usually stored in world._systems or passed in.
                    # Here we search for it.
                    prog_system = None
                    for sys in world._systems:
                        if isinstance(sys, ProgressionSystem):
                            prog_system = sys
                            break

                    if prog_system:
                        rate = prog_system.calculate_sp_rate(entity_uid)
                        sp_gain = rate * sp_effective_time
                        if sp_gain > 0:
                            gains["sp"] = sp_gain

        return gains

    def apply_gains(self, current_timestamp: float, entity_id: str, world: World, gains: Dict[str, float]):
        """
        Apply calculated gains to the entity's attributes or inventory.
        Also updates timestamps.

        Args:
            current_timestamp (float): The current timestamp.
            entity_id (str): The entity's UUID.
            world (World): The ECS world.
            gains (Dict[str, float]): The calculated gains to apply.
        """
        if not gains:
            return

        inventory = None
        if world.has_component(entity_id, InventoryComponent):
            inventory = world.get_component(entity_id, InventoryComponent)

        attr_comp = None
        if world.has_component(entity_id, AttributeComponent):
            attr_comp = world.get_component(entity_id, AttributeComponent)

        prog_comp = None
        if world.has_component(entity_id, ProgressionComponent):
            prog_comp = world.get_component(entity_id, ProgressionComponent)

        for resource_id, amount in gains.items():
            if resource_id == "sp":
                if prog_comp:
                    prog_comp.current_sp += amount
                    # CRITICAL: Update last_tick to now so online loop starts fresh
                    prog_comp.last_tick = current_timestamp
                    prog_comp.active = True

            elif resource_id.startswith("item_"):
                # Add as item. Convert float amount to int (floor)
                count = int(amount)
                if count > 0 and inventory:
                    inventory.add_item(resource_id, count)
            else:
                # Assume attribute
                if attr_comp:
                    current_val = attr_comp.base_values.get(resource_id, 0.0)
                    attr_comp.base_values[resource_id] = current_val + amount