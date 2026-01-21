import pytest
from unittest.mock import MagicMock
from app.ecs.world import World
from app.ecs.entity import Entity
from app.components.battle_components import BattleStateComponent, StrategyComponent
from app.components.attribute_component import AttributeComponent
from app.components.equipment import EquipmentComponent
from app.components.artifact_component import ArtifactComponent
from app.components.skill_state_component import SkillStateComponent
from app.systems.combat_system import CombatSystem
from app.models.combat_models import BattleConfig, CombatLog
from app.models.skill_models import SkillDefinition

@pytest.fixture
def world():
    return World()

@pytest.fixture
def config():
    return BattleConfig()

@pytest.fixture
def test_skill():
    return SkillDefinition(
        id="skill_artifact_dmg",
        name="Artifact DMG",
        skill_type="DAMAGE",
        damage_multiplier=2.0,
        damage_type="physical"
    )

def test_combat_with_artifact(world, config, test_skill):
    # Setup System
    combat_sys = CombatSystem(world, config, skills=[test_skill])

    # 1. Create Combatants
    p1 = world.create_entity(
        BattleStateComponent(current_hp=100, max_hp=100),
        AttributeComponent(base_values={"attr_spd": 100, "attr_atk": 10}),
        EquipmentComponent()
    )
    p2 = world.create_entity(
        BattleStateComponent(current_hp=100, max_hp=100),
        AttributeComponent(base_values={"attr_spd": 100, "attr_atk": 10}),
        StrategyComponent()
    )

    # 2. Create and Equip Artifact on P1
    art_comp = ArtifactComponent(
        owner_id=str(p1.uid),
        trigger_type="interval",
        trigger_value=0.01,
        skill_id="skill_artifact_dmg",
        target_type="enemy_random"
    )
    artifact = world.create_entity(art_comp)

    eq_comp = world.get_component(p1.uid, EquipmentComponent)
    eq_comp.slots["companion"] = str(artifact.uid)

    # 3. Run Battle
    log = combat_sys.run_battle([str(p1.uid), str(p2.uid)], "test_seed")

    # 4. Verify Log contains artifact damage
    artifact_events = [e for e in log.events if e.details.get("source_artifact_id") == str(artifact.uid)]
    assert len(artifact_events) > 0
    evt = artifact_events[0]
    assert evt.details["raw_damage"] >= 20.0

def test_combat_artifact_ignores_costs(world, config):
    # Setup Skill with COST
    expensive_skill = SkillDefinition(
        id="skill_expensive",
        name="Expensive Nuke",
        skill_type="DAMAGE",
        damage_multiplier=5.0,
        damage_type="physical",
        cost={"attr_mp_cur": 100},
        cooldown=100.0
    )

    combat_sys = CombatSystem(world, config, skills=[expensive_skill])

    # 1. Create Combatant with MP
    # Note: CombatSystem._initialize_battle_state will reset MP to attr_mp_max.
    # So we set attr_mp_max to 50, which is LESS than the skill cost (100).
    p1 = world.create_entity(
        BattleStateComponent(current_hp=100, max_hp=100),
        AttributeComponent(base_values={"attr_spd": 100, "attr_atk": 10, "attr_mp_max": 50}),
        EquipmentComponent(),
        SkillStateComponent(skill_slots=[])
    )
    p2 = world.create_entity(
        BattleStateComponent(current_hp=100, max_hp=100),
        AttributeComponent(base_values={"attr_spd": 100, "attr_atk": 10}),
        StrategyComponent()
    )

    # 2. Create Artifact casting Expensive Skill
    art_comp = ArtifactComponent(
        owner_id=str(p1.uid),
        trigger_type="interval",
        trigger_value=0.01,
        skill_id="skill_expensive",
        target_type="enemy_random"
    )
    artifact = world.create_entity(art_comp)

    eq_comp = world.get_component(p1.uid, EquipmentComponent)
    eq_comp.slots["companion"] = str(artifact.uid)

    # 3. Run Battle
    log = combat_sys.run_battle([str(p1.uid), str(p2.uid)], "seed_cost_test")

    # 4. Verify Artifact Triggered despite unaffordable cost (50 < 100)
    artifact_events = [e for e in log.events if e.details.get("source_artifact_id") == str(artifact.uid)]
    assert len(artifact_events) > 0

    # 5. Verify Player MP is NOT deducted
    p1_state = world.get_component(p1.uid, BattleStateComponent)
    # Should stay at max (50) because artifact shouldn't pay costs
    assert p1_state.current_mp == 50.0
