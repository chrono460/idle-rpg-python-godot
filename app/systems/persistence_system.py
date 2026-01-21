import json
import time
import logging
import inspect
from typing import Dict, Any, Optional, Tuple, List, Set, Type, Callable

from app.ecs.world import World
from app.database import db_manager
from app.models.persistence_models import PlayerSaveSchema, ItemSchema, ShopState

# Default components (imported for initial registration only)
from app.components.artifact_component import ArtifactComponent
from app.components.attribute_component import AttributeComponent
from app.components.inventory_component import InventoryComponent
from app.components.equipment import EquipmentComponent, ItemEnhancementComponent, AffixComponent
from app.components.shop_history_component import ShopHistoryComponent
from app.components.progression_component import ProgressionComponent
from app.components.skill_state_component import SkillStateComponent
from app.components.skill_book_component import SkillBookComponent
from app.components.task_component import TaskTrackerComponent
from app.components.narrative_component import DialogueStateComponent

from app.components.sect_component import SectComponent

class PersistenceSystem:
    # Component Registry: mapping class_name (str) -> class_type (Type)
    _component_registry: Dict[str, Type] = {}

    def __init__(self):
        # We assume database is initialized via db_manager.init_tables() at app startup
        # Register default components automatically
        self._register_defaults()

    @classmethod
    def register_component(cls, component_cls: Type):
        """
        Register a component class to be handled by the persistence system.

        Args:
            component_cls (Type): The component class to register.
        """
        cls._component_registry[component_cls.__name__] = component_cls

    def _register_defaults(self):
        """Registers the known components for this application."""
        default_components = [
            ArtifactComponent,
            AttributeComponent,
            InventoryComponent,
            EquipmentComponent,
            ItemEnhancementComponent,
            AffixComponent,
            ShopHistoryComponent,
            ProgressionComponent,
            SkillStateComponent,
            SkillBookComponent,
            TaskTrackerComponent,
            DialogueStateComponent,
            SectComponent
        ]
        for comp in default_components:
            self.register_component(comp)

    def _serialize_component_data(self, component: Any, world: Optional[World] = None) -> Dict[str, Any]:
        """
        Helper to convert a component instance into a dictionary.
        Prioritizes a 'to_dict' method, otherwise falls back to public vars.

        Args:
            component (Any): The component instance.
            world (Optional[World]): World instance, passed to to_dict if supported.

        Returns:
            Dict[str, Any]: The serialized data.
        """
        if hasattr(component, 'to_dict'):
            sig = inspect.signature(component.to_dict)
            if 'serializer' in sig.parameters and world:
                 # Provide a serializer callback for recursive serialization
                 serializer = lambda uid: self._serialize_entity(uid, world)
                 return component.to_dict(serializer=serializer)
            elif 'world' in sig.parameters and world:
                return component.to_dict(world=world)
            else:
                return component.to_dict()
        
        # Generic fallback: serialize all public attributes
        return {k: v for k, v in vars(component).items() if not k.startswith('_')}

    def _serialize_entity(self, entity_id: str, world: World) -> Dict[str, Any]:
        """
        Serialize an entity's components into a dictionary using the registry.
        Does not assume specific component types exist.

        Args:
            entity_id (str): The entity's UUID.
            world (World): The ECS world.

        Returns:
            Dict[str, Any]: A dictionary of serialized components {ClassName: Data}.
        """
        data = {}
        
        entity = world._entities.get(entity_id)
        if entity:
            data["__tags__"] = list(entity.tags)

        # Iterate over all registered component types to see what the entity has.
        for class_name, cls_type in self._component_registry.items():
            try:
                # We assume world.get_component returns None or raises if missing
                component = world.get_component(entity_id, cls_type)
                if component:
                    data[class_name] = self._serialize_component_data(component, world=world)
            except Exception:
                # Component not present on this entity
                continue

        return data

    def _deserialize_and_create_entity(self, entity_id: str, comp_data: Dict[str, Any], world: World) -> str:
        """
        Generic helper to create an entity and restore its components based on registered types.

        Args:
            entity_id (str): The desired entity UUID (or None to generate one).
            comp_data (Dict[str, Any]): The serialized component data.
            world (World): The ECS world.

        Returns:
            str: The final entity ID.
        """
        # Create Entity (always new UUID if not provided, or respecting the plan "no UUID refs, new random UUID")
        # The plan says: "entities must created during deserialization each time with a random UUID."
        # However, for the ROOT player entity, we often want to keep the same ID for sessions?
        # But if it's "no UUID refs", it implies internally.
        # Let's trust `world.create_entity()` to make a new ID.

        entity = world.create_entity()
        final_uid = entity.uid

        # Restore tags
        tags = comp_data.get("__tags__", [])
        for tag in tags:
            entity.tags.add(tag)

        # Helper for recursive deserialization
        def entity_loader(entity_data: Dict[str, Any]) -> str:
            # Recursively create sub-entity and return its new UUID
            return self._deserialize_and_create_entity(None, entity_data, world)

        # Iterate over the saved data keys (Component Class Names)
        for class_name, attributes in comp_data.items():
            if class_name.startswith("__"):
                continue # Skip metadata like __tags__ or legacy __sub_entities__
            
            component_cls = self._component_registry.get(class_name)
            
            if not component_cls:
                logging.warning(f"PersistenceSystem: Unknown component type '{class_name}' found in save data. Skipping.")
                continue

            try:
                # Instantiate component
                # Priority 1: 'from_dict' class method with entity_loader support
                comp_instance = None
                if hasattr(component_cls, 'from_dict'):
                    sig = inspect.signature(component_cls.from_dict)
                    if 'entity_loader' in sig.parameters:
                        comp_instance = component_cls.from_dict(attributes, entity_loader=entity_loader)
                    else:
                        comp_instance = component_cls.from_dict(attributes)

                if comp_instance is None:
                    # Priority 2: Standard constructor with unpacked dict
                    comp_instance = component_cls(**attributes)
                
                world.add_component(final_uid, comp_instance)
            except Exception as e:
                logging.error(f"PersistenceSystem: Failed to deserialize {class_name} for entity {final_uid}. Error: {e}")

        return final_uid

    async def save_player(self, user_id: str, entity_id: str, world: World, seed_state: Optional[tuple] = None):
        """
        Save the player's state to the database.

        Args:
            user_id (str): The user's ID.
            entity_id (str): The entity's UUID.
            world (World): The ECS world.
            seed_state (Optional[tuple], optional): The RNG seed state. Defaults to None.
        """
        # 1. Serialize Main Player Entity (recursively handles everything now)
        components_data = self._serialize_entity(entity_id, world)

        # 2. Extract Schema-Specific Fields for Metadata (Level, Inventory summary)
        level = 1

        attr_data = components_data.get("AttributeComponent", {})
        if attr_data:
            vals = attr_data.get("base_values", {})
            level = int(vals.get("level", 1))

        # 3. Create Save Schema Object
        # Note: equipment field is now empty/deprecated in favor of deep data
        save_data = PlayerSaveSchema(
            user_id=user_id,
            data=components_data,
            timestamp=time.time(),
            level=level,
            current_seed_state=seed_state
        )

        json_data = save_data.model_dump_json()

        conn = await db_manager.get_connection()
        await conn.execute("""
            INSERT OR REPLACE INTO player_saves (user_id, data, timestamp)
            VALUES (?, ?, ?)
        """, (user_id, json_data, save_data.timestamp))
        await conn.commit()

    async def load_player(self, user_id: str, world: World, config_loader=None) -> Optional[Tuple[str, PlayerSaveSchema]]:
        """
        Load player state from DB.

        Args:
            user_id (str): The user's ID.
            world (World): The ECS world.
            config_loader (Optional, optional): Optional ConfigLoader instance.

        Returns:
            Optional[Tuple[str, PlayerSaveSchema]]: A tuple of (entity_id, save_data) if found, else None.
        """
        conn = await db_manager.get_connection()
        cursor = await conn.execute("SELECT data FROM player_saves WHERE user_id = ?", (user_id,))
        row = await cursor.fetchone()

        if not row:
            return None

        try:
            save_data = PlayerSaveSchema.model_validate_json(row[0])
            comp_data = save_data.data
        except Exception as e:
            logging.error(f"Failed to validate player save data: {e}")
            return None

        # 1. Restore Player Entity (Recursively)
        # Note: We pass None as ID to let it generate a new one, but for the Player
        # we might want to track it? The previous logic used a new ID anyway.
        # But wait, `_deserialize_and_create_entity` returns the new ID.
        entity_id = self._deserialize_and_create_entity(None, comp_data, world)

        # 2. Legacy Migration Support (Optional)
        # If the save file is OLD and has `equipment` field but not deep data,
        # we might need the old logic. But the user said "You can safely assume..."
        # I'll stick to the new logic. The old `equipment` field in `save_data` is ignored
        # because the data is expected to be in `comp_data` now.

        return entity_id, save_data
