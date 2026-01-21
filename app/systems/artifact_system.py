import time
from typing import List, Optional, Tuple, Dict, Any
from uuid import UUID
from app.ecs.system import System
from app.ecs.world import World
from app.ecs.entity import Entity
from app.components.artifact_component import ArtifactComponent
from app.components.battle_components import BattleStateComponent
from app.utils.seeded_rng import SeededRNG

class ArtifactSystem(System):
    """
    Manages the triggering of artifacts during combat.
    """

    def __init__(self, world: World):
        self.world = world

    def process(self, dt: float):
        # ArtifactSystem is driven by CombatSystem explicitly, not by the main loop.
        pass

    def process_tick(self, dt: float, artifacts: List[Entity], battle_entities: List[Entity], rng: SeededRNG) -> List[Dict[str, Any]]:
        """
        Advances time for interval-based artifacts and checks triggers.

        Returns:
            List of triggered actions (requests to cast skills).
        """
        actions = []

        for artifact in artifacts:
            comp = self.world.get_component(artifact.uid, ArtifactComponent)
            if not comp or not comp.owner_id or not comp.skill_id:
                continue

            # Check Owner is alive
            try:
                owner_uid = UUID(comp.owner_id)
            except ValueError:
                continue

            owner_state = self.world.get_component(owner_uid, BattleStateComponent)
            if not owner_state or owner_state.is_dead:
                continue

            # Interval Logic
            if comp.trigger_type == "interval":
                comp.accumulated_time += dt
                if comp.accumulated_time >= comp.trigger_value:
                    comp.accumulated_time -= comp.trigger_value

                    action = self._create_action(artifact, comp, battle_entities, rng)
                    if action:
                        actions.append(action)

        return actions

    def process_event(self, event_type: str, context: Dict[str, Any], artifacts: List[Entity], battle_entities: List[Entity], rng: SeededRNG) -> List[Dict[str, Any]]:
        """
        Checks for event-based triggers (e.g., turn_start, on_hit).
        """
        actions = []
        actor_id = context.get("actor_id")

        for artifact in artifacts:
            comp = self.world.get_component(artifact.uid, ArtifactComponent)
            if not comp or not comp.owner_id or not comp.skill_id: continue

            if comp.trigger_type == event_type:
                should_trigger = False

                if event_type == "turn_start":
                    if comp.owner_id == actor_id:
                        should_trigger = True

                if should_trigger:
                    action = self._create_action(artifact, comp, battle_entities, rng)
                    if action:
                        actions.append(action)

        return actions

    def _create_action(self, artifact: Entity, comp: ArtifactComponent, battle_entities: List[Entity], rng: SeededRNG) -> Optional[Dict[str, Any]]:
        target = self._select_target(comp.owner_id, comp.target_type, battle_entities, rng)
        if not target:
            return None

        return {
            "type": "cast_skill",
            "source_artifact_uid": str(artifact.uid),
            "owner_uid": str(comp.owner_id),
            "target_uid": str(target.uid),
            "skill_id": comp.skill_id,
            "seed": rng.random()
        }

    def _select_target(self, owner_uid: str, target_type: str, entities: List[Entity], rng: SeededRNG) -> Optional[Entity]:
        """
        Selects a target based on type.
        """
        # Filter alive entities
        alive = [e for e in entities if not self.world.get_component(e.uid, BattleStateComponent).is_dead]

        enemies = [e for e in alive if str(e.uid) != owner_uid]
        allies = [e for e in alive if str(e.uid) == owner_uid] # currently only self is ally in 1v1

        candidates = []
        if "enemy" in target_type:
            candidates = enemies
        elif "ally" in target_type or "self" in target_type:
            candidates = allies

        if not candidates:
            return None

        if "random" in target_type:
            return rng.choice(candidates)
        elif "lowest_hp" in target_type:
            candidates.sort(key=lambda e: self.world.get_component(e.uid, BattleStateComponent).current_hp)
            return candidates[0]

        # Default
        return candidates[0] if candidates else None
