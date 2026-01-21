import time
from typing import List, Optional, Dict
from app.ecs.system import System
from app.ecs.world import World
from app.ecs.entity import Entity
from app.models.config_models import GameConfig, EntityConfig
from app.models.dungeon_models import DungeonStageDef
from app.models.combat_models import CombatLog
from app.components.attribute_component import AttributeComponent
from app.components.battle_components import BattleStateComponent
from app.systems.combat_system import CombatSystem
from app.utils.seeded_rng import generate_battle_seed

class DungeonSystem(System):
    """
    Manages dungeon stages, spawning enemies, and initiating combat.
    """

    def __init__(self, config: GameConfig, combat_system: CombatSystem):
        self.config = config
        self.combat_system = combat_system
        self._dungeon_map: Dict[str, DungeonStageDef] = {d.id: d for d in config.dungeons}
        # Optimization: Map for O(1) entity config lookup
        self._entity_map: Dict[str, EntityConfig] = {e.config_id: e for e in config.entities}

    def process(self, dt: float):
        """
        Process the system logic.

        Args:
            dt (float): Delta time.
        """
        pass

    def get_dungeons(self) -> List[DungeonStageDef]:
        """Returns the list of available dungeon stages."""
        return self.config.dungeons

    def start_dungeon(self, world: World, player_entity_uid: str, stage_id: str) -> CombatLog:
        """
        Starts a dungeon battle.

        Args:
            world: The ECS World.
            player_entity_uid: The UID of the player.
            stage_id: The ID of the dungeon stage.

        Returns:
            CombatLog: The result of the battle.

        Raises:
            ValueError: If stage or player is invalid.
        """
        if stage_id not in self._dungeon_map:
            raise ValueError(f"Dungeon stage '{stage_id}' not found.")

        stage_def = self._dungeon_map[stage_id]

        # 0. Emit Enter Stage Event (Narrative Trigger)
        if hasattr(world, 'event_bus'):
            world.event_bus.emit("ENTER_STAGE", {
                "entity_uid": player_entity_uid,
                "stage_id": stage_id
            })

        # 1. Spawn Enemy
        enemy_config = self._get_entity_config(stage_def.boss_entity_id)
        if not enemy_config:
            raise ValueError(f"Enemy config '{stage_def.boss_entity_id}' not found for stage '{stage_id}'.")

        enemy_entity = self._spawn_entity(world, enemy_config)

        try:
            # 2. Prepare Battle
            # Generate deterministic seed based on player and time?
            # Or just random since it's a new instance.
            # Principles say: "Deterministic RNG... accept battle_seed at start... NEVER global random".
            # So we must generate a seed.
            # For a new dungeon run, we can generate a seed from system time + player_id to ensure uniqueness but determinism for replay.
            seed = generate_battle_seed(f"{player_entity_uid}_{stage_id}_{time.time()}")

            # Ensure player has BattleState (it might be persistent or temp).
            # If player doesn't have it, add it? GameController usually adds it.
            # But let's check.
            if not world.has_component(player_entity_uid, BattleStateComponent):
                # Add default battle state
                world.add_component(player_entity_uid, BattleStateComponent())

            # 3. Run Battle
            combat_log = self.combat_system.run_battle([str(player_entity_uid), str(enemy_entity.uid)], seed)

            # 4. Handle Rewards (if player won)
            if combat_log.winner_id == str(player_entity_uid):
                # Emit Kill Monster Event
                if hasattr(world, 'event_bus'):
                     world.event_bus.emit("KILL_MONSTER", {
                         "entity_uid": player_entity_uid,
                         "monster_id": stage_def.boss_entity_id
                     })

                self._distribute_rewards(world, player_entity_uid, stage_def)

            return combat_log

        finally:
            # Cleanup Enemy
            world.delete_entity(enemy_entity.uid)

    def _get_entity_config(self, config_id: str):
        return self._entity_map.get(config_id)

    def _spawn_entity(self, world: World, config) -> Entity:
        """Helper to spawn an entity from config (similar to GameController)."""
        components = []
        if "AttributeComponent" in config.components:
            components.append(AttributeComponent(base_values=config.initial_attributes.copy()))
        if "BattleStateComponent" in config.components:
            components.append(BattleStateComponent())

        # Add other components if needed for monsters

        return world.create_entity(*components)

    def _distribute_rewards(self, world: World, player_uid: str, stage: DungeonStageDef):
        # TODO: Implement full reward distribution logic (Inventory, XP, etc.)
        # For now, we assume simple rewards based on configuration or hardcoded for testing.

        # Emit generic COLLECT_ITEM for testing Narrative/Tasks if drops are configured
        # Since DungeonStageDef doesn't strictly define drops in the current model (check model?),
        # we might skip adding items to inventory but we MUST emit the event if we want to test triggers.

        # Let's assume a dummy drop for now or check if stage has rewards.
        # Check app/models/dungeon_models.py
        pass
