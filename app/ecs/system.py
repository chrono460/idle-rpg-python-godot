from abc import ABC, abstractmethod
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from app.ecs.world import World

class System(ABC):
    """
    Abstract base class for all Systems (Processors) in the ECS architecture.
    Systems contain the logic to manipulate components.
    """

    world: 'World'

    @abstractmethod
    def process(self, dt: float):
        """
        Process the system logic.

        Args:
            dt (float): Delta time in seconds.
        """
        raise NotImplementedError
