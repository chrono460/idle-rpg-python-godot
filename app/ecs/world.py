from typing import Dict, List, Type, Any, Optional, Generator, TypeVar, Set
from uuid import UUID
from collections import defaultdict
from app.ecs.entity import Entity
from app.ecs.component import Component
from app.ecs.system import System
from app.ecs.event_bus import EventBus

C = TypeVar("C", bound=Component)
S = TypeVar("S", bound=System)

class ComponentNotFoundError(Exception):
    """Raised when a requested component is not found on an entity."""
    pass

class EntityNotFoundError(Exception):
    """Raised when a requested entity is not found in the world."""
    pass

class World:
    """
    The World class acts as the EntityManager and SystemManager.
    It manages all entities, their components, and the systems that process them.
    """

    def __init__(self):
        """
        Initializes the World with empty component and entity registries, an empty system list,
        and a new EventBus.
        """
        # Stores components: {entity_uid: {ComponentType: ComponentInstance}}
        self._components: Dict[UUID, Dict[Type[Component], Component]] = {}
        # Stores entities for quick lookup validation: {entity_uid: Entity}
        self._entities: Dict[UUID, Entity] = {}
        # Index to quickly find entities by component type: {ComponentType: Set[EntityUID]}
        self._entities_by_component: Dict[Type[Component], Set[UUID]] = defaultdict(set)
        self._systems: List[System] = []
        self.event_bus = EventBus()

    def create_entity(self, *components: Component) -> Entity:
        """
        Creates a new entity and attaches the provided components.

        Args:
            *components: Variable length argument list of Component instances.

        Returns:
            Entity: The newly created entity.
        """
        entity = Entity()
        self._entities[entity.uid] = entity
        self._components[entity.uid] = {}

        for component in components:
            self.add_component(entity.uid, component)

        return entity

    def delete_entity(self, entity_uid: UUID):
        """
        Deletes an entity and all its components from the world.

        Args:
            entity_uid (UUID): The unique identifier of the entity to delete.
        """
        if entity_uid in self._entities:
            # Update index before deleting components
            if entity_uid in self._components:
                for component_type in self._components[entity_uid]:
                    if component_type in self._entities_by_component:
                        self._entities_by_component[component_type].discard(entity_uid)

            del self._entities[entity_uid]
        if entity_uid in self._components:
            del self._components[entity_uid]

    def get_entity(self, entity_uid: UUID) -> Entity:
        """
        Retrieves an entity by its UUID.

        Args:
            entity_uid (UUID): The unique identifier of the entity.

        Returns:
            Entity: The entity instance.

        Raises:
            EntityNotFoundError: If the entity does not exist.
        """
        if entity_uid not in self._entities:
            raise EntityNotFoundError(f"Entity {entity_uid} not found.")
        return self._entities[entity_uid]

    def add_component(self, entity_uid: UUID, component: Component):
        """
        Adds or updates a component for a specific entity.

        Args:
            entity_uid (UUID): The unique identifier of the entity.
            component (Component): The component instance to add.

        Raises:
            EntityNotFoundError: If the entity does not exist.
        """
        if entity_uid not in self._entities:
             raise EntityNotFoundError(f"Cannot add component to non-existent entity {entity_uid}.")

        component_type = type(component)
        self._components[entity_uid][component_type] = component
        self._entities_by_component[component_type].add(entity_uid)

    def get_component(self, entity_uid: UUID, component_type: Type[C]) -> C:
        """
        Retrieves a specific component for an entity.

        Args:
            entity_uid (UUID): The unique identifier of the entity.
            component_type (Type[C]): The class type of the component to retrieve.

        Returns:
            C: The component instance.

        Raises:
            EntityNotFoundError: If the entity does not exist.
            ComponentNotFoundError: If the component is not found on the entity.
        """
        if entity_uid not in self._entities:
            raise EntityNotFoundError(f"Entity {entity_uid} not found.")

        components = self._components.get(entity_uid, {})
        if component_type not in components:
            raise ComponentNotFoundError(f"Component {component_type.__name__} not found for entity {entity_uid}.")

        return components[component_type]

    def has_component(self, entity_uid: UUID, component_type: Type[Component]) -> bool:
        """
        Checks if an entity has a specific component.

        Args:
            entity_uid (UUID): The unique identifier of the entity.
            component_type (Type[Component]): The class type of the component.

        Returns:
            bool: True if the entity has the component, False otherwise.
        """
        if entity_uid not in self._entities:
            return False
        return component_type in self._components.get(entity_uid, {})

    def get_components(self, *component_types: Type[Component]) -> Generator[tuple[Entity, List[Component]], None, None]:
        """
        Yields entities that possess all of the specified component types.

        Optimized to use the component index instead of iterating all entities.

        Args:
            *component_types: Variable length argument list of Component classes.

        Yields:
            tuple[Entity, List[Component]]: A tuple containing the Entity and a list of the requested Component instances.
        """
        if not component_types:
            return

        # Get sets of entity UIDs for each requested component type
        entity_sets = [self._entities_by_component.get(ct, set()) for ct in component_types]

        # If any component type has no entities, intersection is empty
        if not all(entity_sets):
            return

        # Find intersection of all sets (entities having ALL components)
        # Start with the smallest set for performance
        sorted_sets = sorted(entity_sets, key=len)
        common_entities = set(sorted_sets[0])
        for s in sorted_sets[1:]:
            common_entities.intersection_update(s)

        for entity_uid in common_entities:
            # Double check existence (safety against stale index if bugs exist, though shouldn't happen)
            if entity_uid in self._entities:
                components = self._components[entity_uid]
                yield self._entities[entity_uid], [components[ct] for ct in component_types]

    def add_system(self, system: System):
        """
        Registers a system to the world.

        Args:
            system (System): The system instance to add.
        """
        system.world = self
        self._systems.append(system)

    def get_system(self, system_type: Type[S]) -> Optional[S]:
        """
        Retrieves a registered system by its type.

        Args:
            system_type (Type[S]): The class of the system to retrieve.

        Returns:
            Optional[S]: The system instance if found, None otherwise.
        """
        for system in self._systems:
            if isinstance(system, system_type):
                return system
        return None

    def process(self, dt: float):
        """
        Runs the process method of all registered systems.

        Args:
            dt (float): Delta time in seconds.
        """
        for system in self._systems:
            system.process(dt)
