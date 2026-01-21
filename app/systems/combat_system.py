import time
from uuid import UUID
from typing import List, Dict, Optional
from app.ecs.system import System
from app.ecs.world import World
from app.ecs.entity import Entity
from app.components.battle_components import BattleStateComponent, StrategyComponent
from app.components.attribute_component import AttributeComponent
from app.components.equipment import EquipmentComponent
from app.components.artifact_component import ArtifactComponent
from app.components.skill_state_component import SkillStateComponent
from app.models.combat_models import CombatLog, CombatEvent, CombatPayload, BattleConfig
from app.models.skill_models import SkillDefinition
from app.systems.combat_pipeline import CombatPipeline
from app.systems.status_effect_system import StatusEffectSystem
from app.systems.artifact_system import ArtifactSystem
from app.utils.seeded_rng import SeededRNG
from app.utils.object_pool import ObjectPool

class CombatSystem(System):
    """
    Orchestrates the combat loop (CTB), turns, and pipeline.
    Updated to support Skill Slots logic and Artifact Skill Casting.
    """

    def __init__(self, world: World, config: BattleConfig, skills: List[SkillDefinition] = []):
        self.world = world
        self.config = config
        self.pipeline = CombatPipeline(config)
        self.status_system = StatusEffectSystem()
        self.artifact_system = ArtifactSystem(world)
        self.payload_pool = ObjectPool(
            factory=lambda **kwargs: CombatPayload(**kwargs),
            reset_fn=lambda obj, **kwargs: self._reset_payload(obj, **kwargs)
        )
        self._skill_map = {s.id: s for s in skills}

    def _reset_payload(self, payload: CombatPayload, **kwargs):
        payload.reset()
        # Apply new init args
        for k, v in kwargs.items():
            if hasattr(payload, k):
                setattr(payload, k, v)

    def process(self, dt: float):
        pass

    def run_battle(self, entity_ids: List[str], seed: str) -> CombatLog:
        rng = SeededRNG(seed)

        combat_log = CombatLog(
            battle_id=f"battle_{int(time.time())}",
            seed=seed,
            participants=entity_ids
        )

        entities = self._resolve_entities(entity_ids)
        artifacts = self._discover_artifacts(entities)
        self._initialize_battle_state(entities)

        turn_count = 0
        max_turns = 100
        time_since_started = 0.0

        while turn_count < max_turns:
            if self._check_win(entities): break

            # 1. Tick Phase
            min_ticks = float('inf')
            tick_rate = 0.01

            # 1.1 Action Gauge
            for ent in entities:
                state = self.world.get_component(ent.uid, BattleStateComponent)
                if state.is_dead: continue

                speed = max(1.0, state.speed)
                needed = (1000.0 - state.action_gauge) / speed
                needed = max(0.0, needed)
                if needed < min_ticks: min_ticks = needed

                # 1.2 Cooldowns
                for cd in state.skill_cooldowns.values():
                    if cd > 0:
                        ticks_needed = cd / tick_rate
                        ticks_needed = max(0.0, ticks_needed)
                        if ticks_needed < min_ticks: min_ticks = ticks_needed

                # 1.3 Time-based Status Effects
                for effect in state.status_effects:
                    if effect.duration_type == "TIME_BASED" and effect.duration > 0:
                        ticks_needed = effect.duration / tick_rate
                        ticks_needed = max(0.0, ticks_needed)
                        if ticks_needed < min_ticks: min_ticks = ticks_needed

            # 1.4 Artifact Triggers
            for art in artifacts:
                if self.world.has_component(art.uid, ArtifactComponent):
                    comp = self.world.get_component(art.uid, ArtifactComponent)
                    if comp.trigger_type == "interval" and comp.trigger_value > 0:
                        remaining = comp.trigger_value - comp.accumulated_time
                        if remaining > 0:
                            ticks_needed = remaining / tick_rate
                            ticks_needed = max(0.0, ticks_needed)
                            if ticks_needed < min_ticks: min_ticks = ticks_needed

            if min_ticks == float('inf'):
                min_ticks = 1.0

            dt_seconds = min_ticks * tick_rate
            time_since_started += dt_seconds

            # Update Cooldowns
            for ent in entities:
                state = self.world.get_component(ent.uid, BattleStateComponent)
                if state.is_dead: continue

                # Decrement cooldowns
                expired_cds = []
                for skill_id, cd in state.skill_cooldowns.items():
                    state.skill_cooldowns[skill_id] = max(0.0, cd - dt_seconds)
                    if state.skill_cooldowns[skill_id] <= 0:
                        expired_cds.append(skill_id)

                for skill_id in expired_cds:
                    del state.skill_cooldowns[skill_id]

            # Process Artifact Ticks
            artifact_actions = self.artifact_system.process_tick(dt_seconds, artifacts, entities, rng)
            self._process_artifact_actions(artifact_actions, combat_log, turn_count, entities, rng, time_since_started)

            # Advance Gauge
            for ent in entities:
                state = self.world.get_component(ent.uid, BattleStateComponent)
                if state.is_dead: continue
                state.action_gauge += min_ticks * state.speed

            # 2. Action Phase
            ready_entities = [e for e in entities if not self.world.get_component(e.uid, BattleStateComponent).is_dead and self.world.get_component(e.uid, BattleStateComponent).action_gauge >= 1000]
            ready_entities.sort(key=lambda e: (-self.world.get_component(e.uid, BattleStateComponent).action_gauge, str(e.uid)))

            for actor in ready_entities:
                if self._check_win(entities): break

                state = self.world.get_component(actor.uid, BattleStateComponent)
                if state.is_dead: continue

                turn_count += 1

                # Artifact Turn Start
                turn_actions = self.artifact_system.process_event("turn_start", {"actor_id": str(actor.uid)}, artifacts, entities, rng)
                self._process_artifact_actions(turn_actions, combat_log, turn_count, entities, rng, time_since_started)

                combat_log.events.append(CombatEvent(
                    turn_index=turn_count,
                    actor_id=str(actor.uid),
                    event_type="turn_start",
                    timestamp=f"{time_since_started:.2f}",
                    details={"hp": state.current_hp, "gauge": state.action_gauge}
                ))

                # Process Status Effects (DoT, Expiry)
                effect_actions = self.status_system.process_turn_start(str(actor.uid), state)
                for action in effect_actions:
                    self._process_status_action(action, combat_log, turn_count, actor, time_since_started)

                if state.is_dead:
                    combat_log.events.append(CombatEvent(
                        turn_index=turn_count,
                        actor_id=str(actor.uid),
                        event_type="death",
                        timestamp=f"{time_since_started:.2f}",
                        details={"reason": "status_effect"}
                    ))
                    continue

                # Hard Control Checks
                if state.is_stunned or state.is_frozen:
                     combat_log.events.append(CombatEvent(
                        turn_index=turn_count,
                        actor_id=str(actor.uid),
                        event_type="turn_end",
                        timestamp=f"{time_since_started:.2f}",
                        details={"reason": "stunned" if state.is_stunned else "frozen"}
                    ))
                     state.action_gauge -= 1000
                     continue

                # Target Selection (Confusion Check inside)
                target = self._select_target(actor, entities, rng)

                if target:
                    # SELECT ACTION based on Skill Slots
                    selected_skill_id = None
                    selected_skill_def = None # Store def
                    skill_multiplier = 1.0
                    skill_flat_bonus = 0.0
                    damage_type = "physical"
                    skill_type = "DAMAGE"

                    try:
                        skill_state = self.world.get_component(actor.uid, SkillStateComponent)
                        # Iterate slots
                        for skill_id in skill_state.skill_slots:
                            if skill_id:
                                # Lookup Skill Definition
                                skill_def = self._skill_map.get(skill_id)
                                if skill_def:
                                    # 1. Check Cooldown
                                    if state.skill_cooldowns.get(skill_id, 0.0) > 0:
                                        continue

                                    # 2. Check Cost
                                    can_afford = True
                                    for cost_type, amount in skill_def.cost.items():
                                        current_val = 0.0
                                        if cost_type == "attr_mp_cur":
                                            current_val = state.current_mp
                                        elif cost_type == "attr_hp_cur":
                                            current_val = state.current_hp

                                        if current_val < amount:
                                            can_afford = False
                                            break

                                    if not can_afford:
                                        continue

                                    # Passed checks
                                    selected_skill_id = skill_id
                                    selected_skill_def = skill_def
                                    skill_multiplier = skill_def.damage_multiplier
                                    skill_flat_bonus = skill_def.flat_bonus
                                    damage_type = skill_def.damage_type
                                    skill_type = skill_def.skill_type

                                    # Pay Costs
                                    for cost_type, amount in skill_def.cost.items():
                                        if cost_type == "attr_mp_cur":
                                            state.current_mp -= amount
                                        elif cost_type == "attr_hp_cur":
                                            state.current_hp -= amount

                                    # Set Cooldown
                                    if skill_def.cooldown > 0:
                                        state.skill_cooldowns[skill_id] = skill_def.cooldown

                                    break
                    except Exception:
                        pass

                    self._execute_skill(
                        attacker=actor,
                        target=target,
                        skill_id=selected_skill_id,
                        skill_def=selected_skill_def,
                        skill_multiplier=skill_multiplier,
                        skill_flat_bonus=skill_flat_bonus,
                        damage_type=damage_type,
                        skill_type=skill_type,
                        rng=rng,
                        combat_log=combat_log,
                        turn_count=turn_count,
                        timestamp=time_since_started
                    )

                state.action_gauge -= 1000
                combat_log.events.append(CombatEvent(
                    turn_index=turn_count,
                    actor_id=str(actor.uid),
                    event_type="turn_end",
                    timestamp=f"{time_since_started:.2f}",
                    details={}
                ))

        combat_log.winner_id = self._get_winner(entities)
        return combat_log

    def _execute_skill(self, attacker: Entity, target: Entity, skill_id: str, skill_def: Optional[SkillDefinition],
                       skill_multiplier: float, skill_flat_bonus: float, damage_type: str, skill_type: str,
                       rng: SeededRNG, combat_log: CombatLog, turn_count: int, source_artifact_id: Optional[str] = None, timestamp: Optional[float] = None):
        """
        Encapsulates the pipeline execution logic for reuse by Artifacts and Players.
        """

        # Use Object Pool for Payload
        payload = self.payload_pool.get(
            attacker_id=str(attacker.uid),
            target_id=str(target.uid),
            seed=rng.random(),
            damage_type=damage_type,
            skill_type=skill_type,
            skill_multiplier=skill_multiplier,
            skill_flat_bonus=skill_flat_bonus,
            skill_id=skill_id
        )

        try:
            att_attrs = self.world.get_component(attacker.uid, AttributeComponent)
            tar_attrs = self.world.get_component(target.uid, AttributeComponent)
            tar_state = self.world.get_component(target.uid, BattleStateComponent)
            att_state = self.world.get_component(attacker.uid, BattleStateComponent)

            result = self.pipeline.execute(payload, att_attrs, tar_attrs, tar_state, att_state)

            # LOGGING LOGIC
            # If HEAL, result.heal_amount > 0
            if result.skill_type == "HEAL":
                 if result.heal_amount > 0:
                     combat_log.events.append(CombatEvent(
                        turn_index=turn_count,
                        actor_id=str(attacker.uid),
                        event_type="heal",
                        timestamp=f"{timestamp:.2f}",
                        details={
                            "heal": result.heal_amount,
                            "target_id": str(target.uid),
                            "skill_id": skill_id,
                            "is_crit": result.is_crit,
                            "source_artifact_id": source_artifact_id
                        }
                    ))
            else:
                # DAMAGE or MISS
                event_type = "damage" if result.is_hit else "miss"
                details = result.model_dump()
                if skill_id: details["skill_id"] = skill_id
                if source_artifact_id: details["source_artifact_id"] = source_artifact_id

                combat_log.events.append(CombatEvent(
                    turn_index=turn_count,
                    actor_id=str(attacker.uid),
                    event_type=event_type,
                    timestamp=f"{timestamp:.2f}",
                    details=details
                ))

            if result.is_hit:
                 # Apply Status Effects
                 if skill_def and skill_def.apply_status:
                     for status_id in skill_def.apply_status:
                         effect = self.status_system.create_effect(status_id, source_id=str(attacker.uid))
                         if effect:
                             msg = self.status_system.apply_effect(tar_state, effect)
                             combat_log.events.append(CombatEvent(
                                turn_index=turn_count,
                                actor_id=str(attacker.uid),
                                event_type="buff_apply",
                                timestamp=f"{timestamp:.2f}",
                                details={
                                    "status_id": status_id,
                                    "target_id": str(target.uid),
                                    "message": msg
                                }
                            ))

                 # ON_HIT / ON_STRUCK triggers
                 # ... (Existing logic copied from old run_battle loop, simplified here for reuse)
                 on_hit_actions = self.status_system.process_on_hit(att_state, tar_state)
                 for action in on_hit_actions:
                    if action.get("type") == "log":
                         combat_log.events.append(CombatEvent(
                            turn_index=turn_count,
                            actor_id=str(attacker.uid),
                            event_type="trigger_log",
                            timestamp=f"{timestamp:.2f}",
                            details={"message": action["details"], "trigger": "ON_HIT"}
                        ))

                 on_struck_actions = self.status_system.process_on_struck(tar_state, att_state)
                 for action in on_struck_actions:
                     if action.get("type") == "log":
                         combat_log.events.append(CombatEvent(
                             turn_index=turn_count,
                             actor_id=str(target.uid),
                             event_type="trigger_log",
                             timestamp=f"{timestamp:.2f}",
                             details={"message": action["details"], "trigger": "ON_STRUCK"}
                         ))


            # Apply Side Effects (Lifesteal, Reflect)
            if result.lifesteal_amount > 0 and not att_state.is_dead:
                 att_state.current_hp = min(att_state.max_hp, att_state.current_hp + result.lifesteal_amount)
                 combat_log.events.append(CombatEvent(
                    turn_index=turn_count,
                    actor_id=str(attacker.uid),
                    event_type="heal",
                    timestamp=f"{timestamp:.2f}",
                    details={"heal": result.lifesteal_amount, "source": "lifesteal"}
                ))

            if result.reflect_amount > 0 and not att_state.is_dead:
                 att_state.current_hp = max(0.0, att_state.current_hp - result.reflect_amount)
                 combat_log.events.append(CombatEvent(
                    turn_index=turn_count,
                    actor_id=str(target.uid), # Target reflected dmg to attacker
                    event_type="damage",
                    timestamp=f"{timestamp:.2f}",
                    details={"damage": result.reflect_amount, "target_id": str(attacker.uid), "source": "reflect"}
                ))
                 if att_state.current_hp <= 0:
                     att_state.is_dead = True
                     combat_log.events.append(CombatEvent(
                         turn_index=turn_count,
                         actor_id=str(attacker.uid),
                         event_type="death",
                         timestamp=f"{timestamp:.2f}",
                         details={"reason": "reflect", "killer": str(target.uid)}
                     ))

            if tar_state.is_dead:
                 combat_log.events.append(CombatEvent(
                    turn_index=turn_count,
                    actor_id=str(target.uid),
                    event_type="death",
                    timestamp=f"{timestamp:.2f}",
                    details={"killer": str(attacker.uid)}
                ))

        finally:
            self.payload_pool.release(payload)


    def _process_artifact_actions(self, actions: List[Dict], log: CombatLog, turn_index: int, entities: List[Entity], rng: SeededRNG, timestamp: Optional[float] = None):
        """
        Processes actions generated by Artifacts. Now primarily "cast_skill".
        """
        for action in actions:
            if action["type"] == "cast_skill":
                owner_uid = action["owner_uid"]
                target_uid = action["target_uid"]
                skill_id = action["skill_id"]
                source_artifact_uid = action.get("source_artifact_uid")

                owner = next((e for e in entities if str(e.uid) == owner_uid), None)
                target = next((e for e in entities if str(e.uid) == target_uid), None)

                if owner and target:
                    skill_def = self._skill_map.get(skill_id)
                    if skill_def:
                        self._execute_skill(
                            attacker=owner,
                            target=target,
                            skill_id=skill_id,
                            skill_def=skill_def,
                            skill_multiplier=skill_def.damage_multiplier,
                            skill_flat_bonus=skill_def.flat_bonus,
                            damage_type=skill_def.damage_type,
                            skill_type=skill_def.skill_type,
                            rng=rng,
                            combat_log=log,
                            turn_count=turn_index,
                            source_artifact_id=source_artifact_uid,
                            timestamp=timestamp
                        )


    def _process_status_action(self, action: Dict, log: CombatLog, turn_index: int, actor: Entity, timestamp: Optional[float] = None):
        """Helper to process status effect actions (DoT, Heal, etc)"""
        state = self.world.get_component(actor.uid, BattleStateComponent)

        if action["type"] == "log":
            log.events.append(CombatEvent(
                turn_index=turn_index,
                actor_id=str(actor.uid),
                event_type="buff_expire",
                timestamp=f"{timestamp:.2f}",
                details={"message": action["details"]}
            ))
        elif action["type"] == "damage":
            dmg_val = action["value"]
            shields = state.get_shields()
            remaining_dmg = dmg_val
            absorbed = 0.0

            for shield in shields:
                if remaining_dmg <= 0: break
                absorb = min(shield.value, remaining_dmg)
                shield.value -= absorb
                remaining_dmg -= absorb
                absorbed += absorb
                if shield.value <= 0:
                    shield.is_expired = True

            state.current_hp -= remaining_dmg
            state.current_hp = max(0.0, state.current_hp)

            log.events.append(CombatEvent(
                turn_index=turn_index,
                actor_id=str(action["source_id"]), # 来源于
                event_type="damage",
                timestamp=f"{timestamp:.2f}",
                details={
                    "damage": dmg_val,
                    "mitigated": 0.0,
                    "absorbed": absorbed,
                    "final_damage": remaining_dmg,
                    "target_id": str(actor.uid),
                    "source": "status_effect",
                    "effect": action.get("effect_name")
                }
            ))
        elif action["type"] == "heal":
            log.events.append(CombatEvent(
                turn_index=turn_index,
                actor_id=str(actor.uid),
                event_type="heal",
                timestamp=f"{timestamp:.2f}",
                details={"heal": action["value"], "source": "status_effect"}
            ))

    def _resolve_entities(self, entity_ids: List[str]) -> List[Entity]:
        entities = []
        for eid in entity_ids:
            # Optimization: Direct lookup (O(1)) instead of iterating all entities (O(N))
            try:
                uid = UUID(eid)
            except ValueError:
                # If eid is not a valid UUID string, it wouldn't match any entity UID anyway
                raise ValueError(f"Entity {eid} not found.")

            ent = self.world._entities.get(uid)
            if not ent:
                raise ValueError(f"Entity {eid} not found.")

            if not self.world.has_component(uid, BattleStateComponent):
                raise ValueError(f"Entity {eid} missing BattleStateComponent.")

            entities.append(ent)
        return entities

    def _discover_artifacts(self, entities: List[Entity]) -> List[Entity]:
        artifacts = []
        for ent in entities:
            if self.world.has_component(ent.uid, EquipmentComponent):
                eq_comp = self.world.get_component(ent.uid, EquipmentComponent)
                for slot_id, item_uid in eq_comp.slots.items():
                    if not item_uid: continue
                    uid_obj = UUID(f'{item_uid}')
                    if self.world.has_component(uid_obj, ArtifactComponent):
                         art_comp = self.world.get_component(uid_obj, ArtifactComponent)
                         if not art_comp.owner_id:
                             art_comp.owner_id = str(ent.uid)
                         artifacts.append(self.world.get_entity(uid_obj))
        return artifacts

    def _initialize_battle_state(self, entities: List[Entity]):
        for ent in entities:
            state = self.world.get_component(ent.uid, BattleStateComponent)
            state.action_gauge = 0.0
            attr = self.world.get_component(ent.uid, AttributeComponent)

            # Recalculate or snapshot stats
            speed = attr.get_value("attr_spd")
            state.speed = speed if speed > 0 else 10.0

            val = attr.get_value("attr_hp_max")
            state.max_hp = val if val > 0 else 100.0
            state.current_hp = state.max_hp

            # Init MP
            mp_val = attr.get_value("attr_mp_max")
            state.max_mp = mp_val if mp_val > 0 else 50.0
            state.current_mp = state.max_mp
            
            # Clear all status
            state.status_effects.clear()
            
            # Clear all cooldowns
            state.skill_cooldowns.clear()
            
    def _select_target(self, actor: Entity, entities: List[Entity], rng: SeededRNG) -> Optional[Entity]:
        state = self.world.get_component(actor.uid, BattleStateComponent)

        # 1. Confusion Check
        if state.is_confused:
            # Pick ANY living entity (friend or foe) except self
            candidates = [e for e in entities if e.uid != actor.uid and not self.world.get_component(e.uid, BattleStateComponent).is_dead]
            if candidates:
                return rng.choice(candidates)
            return None

        # 2. Taunt Check
        if state.is_taunted:
            # Find the effect causing taunt
            taunt_effect = next((e for e in state.status_effects if "TAUNT" in e.id.upper() or e.effect_type == "CONTROL"), None)
            if taunt_effect and taunt_effect.source_id:
                # Find entity with source_id
                target = next((e for e in entities if str(e.uid) == taunt_effect.source_id), None)
                target_state = self.world.get_component(target.uid, BattleStateComponent) if target else None
                if target and target_state and not target_state.is_dead:
                    return target

        # 3. Standard AI
        candidates = [e for e in entities if e.uid != actor.uid and not self.world.get_component(e.uid, BattleStateComponent).is_dead]
        if not candidates: return None

        if self.world.has_component(actor.uid, StrategyComponent):
            strategy = self.world.get_component(actor.uid, StrategyComponent)
            if strategy.target_priority == "lowest_hp":
                candidates.sort(key=lambda e: self.world.get_component(e.uid, BattleStateComponent).current_hp)
                return candidates[0]
            elif strategy.target_priority == "highest_threat":
                # Placeholder for threat
                pass

        return rng.choice(candidates)

    def _get_alive_teams(self, entities: List[Entity]) -> List[str]:
        return [str(e.uid) for e in entities if not self.world.get_component(e.uid, BattleStateComponent).is_dead]

    def _check_win(self, entities: List[Entity]) -> bool:
        return len(self._get_alive_teams(entities)) <= 1

    def _get_winner(self, entities: List[Entity]) -> Optional[str]:
        alive = self._get_alive_teams(entities)
        return alive[0] if len(alive) == 1 else None
