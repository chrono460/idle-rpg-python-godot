import logging
from typing import Dict, Any, List
from app.ecs.system import System
from app.components.task_component import TaskTrackerComponent
from app.components.inventory_component import InventoryComponent
from app.models.config_models import TaskDefinition

logger = logging.getLogger(__name__)

class TaskSystem(System):
    """
    Monitors game events and updates task progress.
    """

    def __init__(self, task_configs: List[TaskDefinition]):
        self.task_configs: Dict[str, TaskDefinition] = {t.task_id: t for t in task_configs}

    def initialize(self):
        """
        Subscribes to relevant events.
        Should be called after the system is added to the world.
        """
        if hasattr(self.world, 'event_bus'):
            self.world.event_bus.subscribe("NEW_USER_LOGIN", self.on_new_user_login)
            self.world.event_bus.subscribe("KILL_MONSTER", self.on_kill_monster)
            self.world.event_bus.subscribe("COLLECT_ITEM", self.on_collect_item)
            self.world.event_bus.subscribe("ASSIGN_TASK", self.on_assign_task)
            # Add more subscriptions as needed
        else:
            logger.error("World has no event_bus initialized!")

    def process(self, dt: float):
        """
        Process the system logic.

        Args:
            dt (float): Delta time.
        """
        # TaskSystem is reactive, so process loop might be empty or used for time-limited tasks.
        pass

    def on_new_user_login(self, payload: Dict[str, Any]):
        """
        Event handler for the first login of a new user.

        Args:
            payload (Dict[str, Any]): Payload containing "entity_uid" (UUID) and "monster_id" (str).
        """
        entity_uid = payload.get("entity_uid")

        if not entity_uid:
            return
        
        self.assign_task(entity_uid, "new_user_login")
        self._update_progress(entity_uid, "new_user_login", "")
        
    def on_kill_monster(self, payload: Dict[str, Any]):
        """
        Event handler for monster kills.

        Args:
            payload (Dict[str, Any]): Payload containing "entity_uid" (UUID) and "monster_id" (str).
        """
        entity_uid = payload.get("entity_uid")
        monster_id = payload.get("monster_id")

        if not entity_uid or not monster_id:
            return

        self._update_progress(entity_uid, "kill_monster", monster_id)

    def on_collect_item(self, payload: Dict[str, Any]):
        """
        Event handler for item collection.

        Args:
            payload (Dict[str, Any]): Payload containing "entity_uid", "item_id", and optional "count".
        """
        entity_uid = payload.get("entity_uid")
        item_id = payload.get("item_id")
        count = payload.get("count", 1)

        if not entity_uid or not item_id:
            return

        self._update_progress(entity_uid, "collect_item", item_id, count)

    def on_assign_task(self, payload: Dict[str, Any]):
        """
        Event handler for manual task assignment (e.g., via Dialogue).

        Args:
            payload: {"entity_uid": UUID, "task_id": str}
        """
        entity_uid = payload.get("entity_uid")
        task_id = payload.get("task_id")
        if entity_uid and task_id:
            self.assign_task(entity_uid, task_id)

    def _update_progress(self, entity_uid, task_type: str, target_id: str, amount: int = 1):
        if not self.world.has_component(entity_uid, TaskTrackerComponent):
            return

        tracker = self.world.get_component(entity_uid, TaskTrackerComponent)

        # Check all active tasks
        # In a real scenario, you might index tasks by type/target for performance
        completed_now = []

        for task_id, current_progress in tracker.active_tasks.items():
            task_def = self.task_configs.get(task_id)
            if not task_def:
                continue

            if task_def.type == task_type and task_def.target_id == target_id:
                tracker.active_tasks[task_id] += amount
                if tracker.active_tasks[task_id] >= task_def.count:
                    completed_now.append(task_id)

        for task_id in completed_now:
            self.complete_task(entity_uid, tracker, task_id)

    def complete_task(self, entity_uid, tracker: TaskTrackerComponent, task_id: str):
        if task_id in tracker.active_tasks:
            del tracker.active_tasks[task_id]
        tracker.completed_tasks.add(task_id)

        task_def = self.task_configs.get(task_id)
        logger.info(f"Entity {entity_uid} completed task: {task_def.name if task_def else task_id}")

        self.world.event_bus.emit("TASK_COMPLETED", {"entity_uid": entity_uid, "task_id": task_id})

        # Here we would distribute rewards
        self._distribute_rewards(entity_uid, task_def.rewards)

        # Check for chain follow-up
        if task_def and task_def.chain_id:
             self._activate_next_in_chain(entity_uid, tracker, task_def.chain_id, task_id)
    
    def _distribute_rewards(self, entity_uid, rewards: Dict[str, int]):
        if not self.world.has_component(entity_uid, InventoryComponent):
            return

        # TODO: need a mailbox system to prevent inventory overflow
        inv = self.world.get_component(entity_uid, InventoryComponent)
        for item, count in rewards.items():
            inv.add_item(item, count)

    def _activate_next_in_chain(self, entity_uid, tracker, chain_id, completed_task_id):
        # Naive implementation: Find tasks with same chain_id that are not completed/active
        # Better: TaskDefinition should have 'next_task_id' or similar.
        pass

    def assign_task(self, entity_uid, task_id: str):
        """
        Manually assigns a task to an entity.

        Args:
            entity_uid (UUID): The entity's UUID.
            task_id (str): The ID of the task to assign.
        """
        if not self.world.has_component(entity_uid, TaskTrackerComponent):
            return

        tracker = self.world.get_component(entity_uid, TaskTrackerComponent)

        if task_id in tracker.completed_tasks or task_id in tracker.active_tasks:
            return

        if task_id not in self.task_configs:
            logger.error(f"Task {task_id} not found in config.")
            return

        tracker.active_tasks[task_id] = 0
        logger.info(f"Assigned task {task_id} to entity {entity_uid}")
