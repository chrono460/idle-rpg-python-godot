
import pytest
import time
from uuid import uuid4
from app.ecs.world import World
from app.ecs.entity import Entity
from app.components.battle_components import BattleStateComponent, StatusEffect
from app.components.attribute_component import AttributeComponent
from app.components.equipment import EquipmentComponent
from app.components.artifact_component import ArtifactComponent
from app.components.skill_state_component import SkillStateComponent
from app.systems.combat_system import CombatSystem
from app.models.combat_models import BattleConfig
from app.models.skill_models import SkillDefinition

class TestCombatTickPrecision:
    def test_artifact_triggers_precision(self):
        # 1. Setup World and Entity
        world = World()

        # 2. Components
        # Very slow speed => Large ticks if only based on Action Gauge
        # Speed 1 => 1000 ticks to fill gauge.
        # 1000 ticks * 0.01s = 10 seconds.
        attrs = AttributeComponent()
        attrs.base_values["attr_spd"] = 1.0
        attrs.base_values["attr_hp_max"] = 100.0

        battle_state = BattleStateComponent()
        skill_state = SkillStateComponent()
        eq_comp = EquipmentComponent()

        entity = world.create_entity(attrs, battle_state, skill_state, eq_comp)
        entity_uid = entity.uid

        # Artifact
        # Interval 1.0s.
        # In 10 seconds (one turn of entity), it should trigger ~10 times.

        artifact_comp = ArtifactComponent(
            owner_id=str(entity_uid),
            skill_id="test_skill",
            trigger_type="interval",
            trigger_value=1.0, # 1 second interval
            target_type="self"
        )
        artifact_entity = world.create_entity(artifact_comp)
        artifact_uid = artifact_entity.uid

        # Link Artifact to Entity via Equipment (CombatSystem._discover_artifacts uses this)
        eq_comp.slots["artifact_slot"] = str(artifact_uid)
        # Note: eq_comp is already in world, but it's a reference, so modification reflects.

        # 3. Setup Combat System
        config = BattleConfig()

        # Dummy skill definition
        skill_def = SkillDefinition(
            id="test_skill",
            name="Test Skill",
            skill_type="DAMAGE",
            damage_multiplier=1.0
        )

        combat_system = CombatSystem(world, config, skills=[skill_def])

        # 4. Run Battle
        # We need to stop after some time. CombatSystem.run_battle runs until win or max turns.
        # With 1 entity, _check_win returns True immediately (alive teams <= 1).
        # Wait, _check_win: len(alive_teams) <= 1.
        # If we have 1 entity, it's 1 team. So it returns True immediately?
        # Let's check _check_win in CombatSystem.
        # return len(self._get_alive_teams(entities)) <= 1

        # So a 1-entity battle ends immediately.
        # I need at least 2 entities to make it run.

        # Entity 2 (Dummy Target)
        attrs2 = AttributeComponent()
        attrs2.base_values["attr_spd"] = 1.0
        attrs2.base_values["attr_hp_max"] = 1000.0 # High HP to survive

        target = world.create_entity(attrs2, BattleStateComponent(), SkillStateComponent())
        target_uid = target.uid

        # Now we have 2 entities. Battle should run.

        # We want to limit the battle to avoid running too long, but max_turns=100 is default.
        # With speed 1, 100 turns is huge time.
        # But we only need to verify the *first* Action Gauge fill (10 seconds).
        # During this 10s, Artifact should trigger 10 times.
        # If tick precision is bad, it triggers 1 time.

        # However, CombatSystem.run_battle will run until someone dies or 100 turns.
        # We can subclass CombatSystem to stop early or just count events in the log.
        # Or let it run for a few turns.

        log = combat_system.run_battle([str(entity_uid), str(target_uid)], seed="test_seed")

        # 5. Analyze Log
        # Count "cast_skill" events from artifact or "damage" events sourced from artifact.

        artifact_triggers = 0
        for event in log.events:
            # ArtifactSystem emits "cast_skill" action which calls _execute_skill
            # _execute_skill logs "damage" with source_artifact_id if present.
            if event.event_type == "damage" and event.details.get("source_artifact_id") == str(artifact_uid):
                artifact_triggers += 1
            elif event.event_type == "heal" and event.details.get("source_artifact_id") == str(artifact_uid):
                artifact_triggers += 1

        print(f"Artifact triggers: {artifact_triggers}")

        # If correct: In 100 turns (each 10s), we should have ~1000 triggers.
        # If incorrect: 1 trigger per turn => 100 triggers.
        # Huge difference.

        # Just checking > 100 should be enough to prove it works better than 1 per turn.
        # Actually, let's just check relative to turns.
        # turns = max(e.turn_index for e in log.events)
        # expected_triggers_per_turn = 10.0

        # If fail, triggers will be approx equal to turns (or close).

        turns = 0
        if log.events:
             turns = max((e.turn_index for e in log.events), default=0)

        print(f"Total Turns: {turns}")

        # With flawed logic:
        # 1 tick = 10s.
        # Artifact trigger accumulated += 10s.
        # Checks >= 1.0s. Triggers ONCE.
        # accumulated -= 1.0s. Becomes 9.0s.
        # Next loop... wait, CombatSystem loop:
        # Tick Phase (advances 10s) -> Artifact Trigger (1 time) -> Action Phase (Entity 1 turn).
        # So 1 artifact trigger per turn.

        # With fixed logic:
        # Tick Phase (advances 1s) -> Artifact Trigger (1 time) -> ... -> Repeat 10 times -> Action Phase (Entity 1 turn).
        # So 10 artifact triggers per turn.

        assert artifact_triggers > turns * 2, f"Expected > {turns*2} triggers (approx {turns*10}), got {artifact_triggers}. Fix required."
