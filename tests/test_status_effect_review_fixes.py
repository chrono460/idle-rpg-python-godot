import pytest
from app.ecs.world import World
from app.ecs.entity import Entity
from app.components.attribute_component import AttributeComponent
from app.components.battle_components import BattleStateComponent, StatusEffect
from app.systems.attribute_system import AttributeCalculationSystem
from app.systems.combat_pipeline import CombatPipeline
from app.models.combat_models import CombatPayload, BattleConfig
from app.models.config_models import GameConfig, FormulaDef

@pytest.fixture
def mock_config():
    config = GameConfig(
        attributes=[],
        formulas=[
            FormulaDef(target_attr="attr_atk", expression="attr_str * 2", dependencies=["attr_str"])
        ],
        entities=[]
    )
    return config

@pytest.fixture
def battle_config():
    return BattleConfig(
        hit_chance_formula="1.0",
        crit_chance_formula="0.0",
        damage_formula="attacker.attr_atk",
        defense_formula="damage", # No mitigation for simplicity
        mitigation_k_formula="100"
    )

def test_stat_mod_application(mock_config):
    world = World()
    # Actually AttributeCalculationSystem init takes config.
    system = AttributeCalculationSystem(mock_config)
    system.world = world

    # Create Entity
    entity = Entity(uid="test_ent")
    world._entities[entity.uid] = entity
    world._components[entity.uid] = {}

    # Add Attribute Component
    attr_comp = AttributeComponent(
        base_values={"attr_str": 10.0, "attr_atk": 0.0}
    )
    world.add_component(entity.uid, attr_comp)

    # Add Battle Component
    battle_comp = BattleStateComponent()
    world.add_component(entity.uid, battle_comp)

    # 1. Base Calculation Check
    # Atk = Str * 2 = 20
    system.process(0.1)
    assert attr_comp.final_values["attr_atk"] == 20.0

    # 2. Add Flat Modifier Buff (e.g. Empower Flat +10)
    buff_flat = StatusEffect(
        id="buff_flat", name="Flat Buff", effect_type="STAT_MOD",
        trigger_condition="PASSIVE", duration_type="TURN_BASED",
        stat_id="attr_atk", value=10.0, modifier_type="FLAT"
    )
    battle_comp.status_effects.append(buff_flat)
    attr_comp._is_dirty = True

    system.process(0.1)
    # Atk = (20 + 10) = 30
    assert attr_comp.final_values["attr_atk"] == 30.0

    # 3. Add PCT Modifier Buff (e.g. Empower PCT +50%)
    buff_pct = StatusEffect(
        id="buff_pct", name="Pct Buff", effect_type="STAT_MOD",
        trigger_condition="PASSIVE", duration_type="TURN_BASED",
        stat_id="attr_atk", value=0.5, modifier_type="PCT"
    )
    battle_comp.status_effects.append(buff_pct)
    attr_comp._is_dirty = True

    system.process(0.1)
    # Formula logic in system:
    # final_val = (base_calculated + flat_val) * (1.0 + pct_val)
    # Base=20, Flat=10, Pct=0.5
    # (20 + 10) * 1.5 = 30 * 1.5 = 45.0
    assert attr_comp.final_values["attr_atk"] == 45.0

    # 4. Remove Flat Buff
    battle_comp.status_effects.remove(buff_flat)
    attr_comp._is_dirty = True
    system.process(0.1)
    # Base=20, Flat=0, Pct=0.5
    # 20 * 1.5 = 30.0
    assert attr_comp.final_values["attr_atk"] == 30.0

def test_pipeline_sleep_removal(battle_config):
    pipeline = CombatPipeline(battle_config)

    att_attrs = AttributeComponent(base_values={"attr_atk": 10.0})
    tar_attrs = AttributeComponent(base_values={})
    tar_state = BattleStateComponent(current_hp=100.0, max_hp=100.0)

    # Apply Sleep
    sleep_effect = StatusEffect(
        id="effect_sleep", name="Sleep", effect_type="CONTROL",
        trigger_condition="PASSIVE", duration_type="TURN_BASED",
        is_expired=False
    )
    tar_state.status_effects.append(sleep_effect)
    tar_state.is_stunned = True # Sleep implies stun often, but pipeline checks for 'SLEEP' ID

    payload = CombatPayload(attacker_id="A", target_id="B", seed=0.1)
    payload.skill_multiplier = 1.0

    result = pipeline.execute(payload, att_attrs, tar_attrs, tar_state)

    # Damage > 0 should remove sleep
    assert result.final_damage > 0
    assert sleep_effect.is_expired == True
    assert "WAKE_UP" in result.tags

def test_pipeline_reflect(battle_config):
    pipeline = CombatPipeline(battle_config)

    att_attrs = AttributeComponent(base_values={"attr_atk": 10.0})
    # Target has 20% Reflect
    tar_attrs = AttributeComponent(base_values={"attr_reflect": 0.2})
    tar_state = BattleStateComponent(current_hp=100.0, max_hp=100.0)

    payload = CombatPayload(attacker_id="A", target_id="B", seed=0.1)
    payload.skill_multiplier = 1.0

    result = pipeline.execute(payload, att_attrs, tar_attrs, tar_state)

    # Damage = 10. Reflect = 10 * 0.2 = 2.0
    assert result.reflect_amount == 2.0

def test_pipeline_lifesteal(battle_config):
    pipeline = CombatPipeline(battle_config)

    # Attacker has 20% Lifesteal
    att_attrs = AttributeComponent(base_values={"attr_atk": 10.0, "attr_lifesteal": 0.2})
    tar_attrs = AttributeComponent(base_values={})
    tar_state = BattleStateComponent(current_hp=100.0, max_hp=100.0)

    payload = CombatPayload(attacker_id="A", target_id="B", seed=0.1)
    payload.skill_multiplier = 1.0

    result = pipeline.execute(payload, att_attrs, tar_attrs, tar_state)

    # Damage = 10. Lifesteal = 10 * 0.2 = 2.0
    assert result.lifesteal_amount == 2.0
