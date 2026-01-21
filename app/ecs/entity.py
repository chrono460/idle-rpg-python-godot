from typing import Set
from uuid import UUID, uuid4
from dataclasses import dataclass, field

@dataclass
class Entity:
    """
    Represents an Entity in the ECS architecture.

    Attributes:
        uid (UUID): A unique identifier for the entity.
        tags (Set[str]): A set of string tags for quick identification or categorization.
    """
    uid: UUID = field(default_factory=uuid4)
    tags: Set[str] = field(default_factory=set)

    def __hash__(self) -> int:
        """
        Returns the hash of the entity based on its UID.

        Returns:
            int: The hash value of the entity's UID.
        """
        return hash(self.uid)

    def __eq__(self, other: object) -> bool:
        """
        Checks equality between this entity and another object.

        Args:
            other (object): The object to compare with.

        Returns:
            bool: True if the other object is an Entity and has the same UID, False otherwise.
        """
        if not isinstance(other, Entity):
            return False
        return self.uid == other.uid
