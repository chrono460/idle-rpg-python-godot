from typing import Dict, List, Set, Optional
from app.ecs.component import Component

class TaskTrackerComponent(Component):
    """
    Tracks the progress of tasks and completed achievements for an entity.

    Attributes:
        active_tasks (Dict[str, int]): Mapping of task_id to current progress count.
        completed_tasks (Set[str]): Set of completed task_ids.
    """
    def __init__(self):
        # Active tasks: {task_id: current_progress_count}
        self.active_tasks: Dict[str, int] = {}
        # Completed tasks/achievements: Set of task_ids
        self.completed_tasks: Set[str] = set()

    def to_dict(self) -> dict:
        """
        Serializes the component to a dictionary.

        Returns:
            dict: The serialized component data.
        """
        return {
            "active_tasks": self.active_tasks,
            "completed_tasks": list(self.completed_tasks)
        }

    @classmethod
    def from_dict(cls, data: dict) -> 'TaskTrackerComponent':
        """
        Deserializes a dictionary to a TaskTrackerComponent.

        Args:
            data (dict): The dictionary containing component data.

        Returns:
            TaskTrackerComponent: The initialized component.
        """
        comp = cls()
        comp.active_tasks = data.get("active_tasks", {})
        comp.completed_tasks = set(data.get("completed_tasks", []))
        return comp
