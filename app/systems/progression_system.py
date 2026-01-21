import logging
import random
import time
from typing import Dict, List, Tuple
from app.ecs.system import System
from app.components.progression_component import ProgressionComponent
from app.components.attribute_component import AttributeComponent
from app.components.inventory_component import InventoryComponent
from app.components.task_component import TaskTrackerComponent
from app.models.config_models import ProgressionConfig

logger = logging.getLogger(__name__)

class ProgressionSystem(System):
    """
    Handles spiritual energy gain and stage breakthroughs.
    """

    def __init__(self, progression_configs: List[ProgressionConfig]):
        self.configs: Dict[str, ProgressionConfig] = {p.stage_id: p for p in progression_configs}

    def process(self, dt: float):
        """
        Calculates online passive spiritual energy gain based on time elapsed since last tick.

        Args:
            dt (float): Delta time (unused for now as we use current_time delta).
        """
        current_time = time.time()

        # We iterate through all entities with ProgressionComponent
        # Note: In a large scale system, we might want to query specifically for online players
        # or have the Controller drive this for active sessions only.
        # But per ECS design, we iterate components.
        # Ideally, we only process entities that are "active" (online).
        # Since the World contains all entities (some might be offline players if not unloaded?),
        # we rely on the Controller to unload offline players.
        # So all entities in self.world should be active.

        # We need to find entities with ProgressionComponent
        # The base System/World doesn't expose a fast "get_entities_with_component"
        # unless we iterate all entities.
        # Assuming World._entities is accessible or we scan.
        # Optimization: GameController could register active entities, but here we scan.

        for entity in list(self.world._entities.values()):
             if self.world.has_component(entity.uid, ProgressionComponent):
                 self._process_entity_sp(entity.uid, current_time)

    def _process_entity_sp(self, entity_uid: str, current_time: float):
        prog_comp = self.world.get_component(entity_uid, ProgressionComponent)
        
        if not prog_comp.active:
            return

        if prog_comp.last_tick <= 0:
            prog_comp.last_tick = current_time
            return

        delta = current_time - prog_comp.last_tick

        # Update interval (e.g. every 1 second) to avoid float jitter and spam
        if delta >= 1.0:
            rate = self.calculate_sp_rate(entity_uid)
            gain = rate * delta

            prog_comp.current_sp += gain
            prog_comp.last_tick = current_time

            # Optional: Log or emit only on significant events to save IO
            # logger.debug(f"Entity {entity_uid} gained {gain:.2f} spiritual energy over {delta:.2f}s")

    def calculate_sp_rate(self, entity_uid: str) -> float:
        """
        Calculates the spiritual energy gain rate (per second).
        Formula: Base * TierMultiplier * (1 + AttrBonus + PassiveBonus)

        Args:
            entity_uid (str): The entity's UUID.

        Returns:
            float: The calculated spiritual energy rate.
        """
        # Defaults
        base_rate = 1.0
        tier_mult = 1.0
        attr_bonus_pct = 0.0

        # 1. Progression Tier Multiplier
        prog_comp = self.world.get_component(entity_uid, ProgressionComponent)
        if prog_comp:
            stage_conf = self.configs.get(prog_comp.current_stage_id)
            if stage_conf:
                tier_mult = stage_conf.tier_multiplier

        # 2. Attributes
        if self.world.has_component(entity_uid, AttributeComponent):
            attr_comp = self.world.get_component(entity_uid, AttributeComponent)
            base_rate = attr_comp.get_value("attr_sp_gain_base", 0.0)
            attr_bonus_pct = attr_comp.get_value("attr_sp_gain_pct", 0.0)

        # Calculation
        # (Base * Tier) * (1 + Bonus%)
        # Note: attr_sp_gain_pct is usually 0.0 (0%) to 1.0 (100%) etc.
        # If it's integer percentage (e.g. 10), divide by 100.
        # Based on config default 0.0, assuming it's float representation (0.1 = 10%).

        final_rate = (base_rate * tier_mult) * (1.0 + attr_bonus_pct)
        return max(0.0, final_rate)

    def add_sp(self, entity_uid, amount: float):
        if not self.world.has_component(entity_uid, ProgressionComponent):
            return

        comp = self.world.get_component(entity_uid, ProgressionComponent)
        comp.current_sp += amount
        logger.info(f"Entity {entity_uid} gained {amount} spiritual_energy. Total: {comp.current_sp}")

    def check_requirements(self, entity_uid) -> Tuple[bool, str]:
        """
        Checks if the entity meets the requirements for the next stage.

        Args:
            entity_uid (str): The entity's UUID.

        Returns:
            Tuple[bool, str]: (is_met, reason).
        """
        if not self.world.has_component(entity_uid, ProgressionComponent):
            return False, "No ProgressionComponent"

        prog_comp = self.world.get_component(entity_uid, ProgressionComponent)
        current_stage = self.configs.get(prog_comp.current_stage_id)

        if not current_stage or not current_stage.next_stage_id:
            return False, "Max Level Reached"

        reqs = current_stage.requirements

        # 0. spiritual_energy Requirement
        if reqs.min_sp > 0:
            if prog_comp.current_sp < reqs.min_sp:
                return False, f"spiritual_energy {prog_comp.current_sp} < {reqs.min_sp}"

        # 1. Attribute Requirements
        if reqs.attr_req:
             if not self.world.has_component(entity_uid, AttributeComponent):
                 return False, "Missing AttributeComponent"
             attr_comp = self.world.get_component(entity_uid, AttributeComponent)
             for attr, val in reqs.attr_req.items():
                 current_val = attr_comp.get_value(attr)
                 if current_val < val:
                     return False, f"Attribute {attr} {current_val} < {val}"

        # 2. Quest Requirements
        if reqs.quest_req:
            if not self.world.has_component(entity_uid, TaskTrackerComponent):
                return False, "Missing TaskTrackerComponent"
            task_comp = self.world.get_component(entity_uid, TaskTrackerComponent)
            if reqs.quest_req not in task_comp.completed_tasks:
                return False, f"Quest {reqs.quest_req} not completed"

        # 3. Item Requirements (Resource Cost)
        if reqs.resource_cost:
            if not self.world.has_component(entity_uid, InventoryComponent):
                 return False, "Missing InventoryComponent"
            inv_comp = self.world.get_component(entity_uid, InventoryComponent)

            for item_id, count in reqs.resource_cost.items():
                if inv_comp.get_item_count(item_id) < count:
                    return False, f"Not enough {item_id}"

        return True, "Ready"

    def attempt_breakthrough(self, entity_uid) -> Tuple[bool, str]:
        """
        Attempts to breakthrough to the next stage.
        Consumes resources if successful (or failed, depending on design).

        Args:
            entity_uid (str): The entity's UUID.

        Returns:
            Tuple[bool, str]: (success, message).
        """
        is_ready, reason = self.check_requirements(entity_uid)
        if not is_ready:
            return False, reason

        prog_comp = self.world.get_component(entity_uid, ProgressionComponent)
        current_stage = self.configs.get(prog_comp.current_stage_id)

        # Consume resources
        if current_stage.requirements.resource_cost:
             inv_comp = self.world.get_component(entity_uid, InventoryComponent)
             for item_id, count in current_stage.requirements.resource_cost.items():
                 inv_comp.remove_item(item_id, count)

        # RNG Check
        if random.random() > current_stage.requirements.probability:
            # Handle Failure
            self._handle_failure(entity_uid, current_stage)
            return False, "Breakthrough Failed"

        # Success
        next_id = current_stage.next_stage_id
        prog_comp.current_stage_id = next_id
        prog_comp.current_sp -= current_stage.requirements.min_sp # Carry over spiritual_energy.
        self._update_attribute_modifiers(entity_uid)

        logger.info(f"Entity {entity_uid} breakthrough to {next_id}!")
        self.world.event_bus.emit("BREAKTHROUGH_SUCCESS", {"entity_uid": entity_uid, "new_stage": next_id})

        return True, "Success"

    def _handle_failure(self, entity_uid, stage_config):
        logger.info(f"Entity {entity_uid} failed breakthrough.")
        # Apply penalties
        pass

    def _update_attribute_modifiers(self, entity_uid):
        """
        Aggregates all stats reward from breakthrough and updates AttributeComponent.

        Args:
            entity_uid (str): The entity's UUID.
        """
        try:
            attr_comp = self.world.get_component(entity_uid, AttributeComponent)
            prog_comp = self.world.get_component(entity_uid, ProgressionComponent)
        except Exception:
            return

        # 1. Calculate totals from tree
        current_stage = self.configs.get(prog_comp.current_stage_id)
        new_modifiers: Dict[str, float] = {}

        # Add new bonuses
        for attr, val in current_stage.rewards.items():
            new_modifiers[attr] = new_modifiers.get(attr, 0.0) + val
            prog_comp.active_modifiers[attr] = prog_comp.active_modifiers.get(attr, 0.0) + val

        # 2. Update AttributeComponent
        # Add new bonuses
        for attr, val in new_modifiers.items():
            attr_comp.modifiers[attr] = attr_comp.modifiers.get(attr, 0.0) + val
