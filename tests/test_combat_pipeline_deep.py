import pytest
from app.components.attribute_component import AttributeComponent
from app.components.battle_components import BattleStateComponent, StatusEffect
from app.models.combat_models import BattleConfig, CombatPayload
from app.systems.combat_pipeline import CombatPipeline

@pytest.fixture
def config():
    return BattleConfig()

@pytest.fixture
def pipeline(config):
    return CombatPipeline(config)

@pytest.fixture
def attacker():
    c = AttributeComponent()
    c.set_base_value("attr_atk", 100.0)
    c.set_base_value("attr_hit", 100.0)
    c.set_base_value("attr_crit", 0.0)
    c.set_base_value("attr_dmg_amp", 0.0)
    c.set_base_value("attr_lifesteal", 0.0)
    return c

@pytest.fixture
def target():
    c = AttributeComponent()
    c.set_base_value("attr_def", 100.0)
    c.set_base_value("attr_eva", 0.0)
    c.set_base_value("attr_crit_res", 0.0)
    c.set_base_value("attr_dmg_red", 0.0)
    return c

@pytest.fixture
def target_state():
    return BattleStateComponent(current_hp=1000, max_hp=1000)

def test_pipeline_basic_damage(pipeline, attacker, target, target_state):
    # Damage = 100
    # Mitigation = 100 / (100 + 100) = 0.5
    # Mitigated = 100 * (1 - 0.5) = 50

    payload = CombatPayload(attacker_id="a", target_id="b", seed=0.1)
    # Mock RNG in test is hard without seeding pipeline's internal RNG per call?
    # The pipeline creates a SeededRNG(payload.seed).
    # Seed 0.1 usually gives specific values.
    # However, to test math, we can inspect payload results.

    res = pipeline.execute(payload, attacker, target, target_state)

    assert res.is_hit
    assert not res.is_crit
    assert res.raw_damage == 100.0

    # Mitigation formula: damage * (1 - (def / (def + 100)))
    # 100 * (1 - (100/200)) = 100 * 0.5 = 50
    assert abs(res.mitigated_damage - 50.0) < 0.1
    assert abs(res.final_damage - 50.0) < 0.1
    assert target_state.current_hp == 950.0

def test_pipeline_shield_absorption(pipeline, attacker, target, target_state):
    # Add shield
    shield = StatusEffect(id="s1", name="Shield", effect_type="SHIELD", value=30.0, shield_priority=10)
    target_state.status_effects.append(shield)

    payload = CombatPayload(attacker_id="a", target_id="b", seed=0.1)

    # Expected Dmg 50
    res = pipeline.execute(payload, attacker, target, target_state)

    assert abs(res.final_damage - 20.0) < 0.1 # 50 - 30 = 20
    assert res.absorbed_by_shield == 30.0
    assert shield.value <= 0 # Depleted
    assert "SHIELD_BREAK" in res.tags

def test_pipeline_miss(pipeline, attacker, target, target_state):
    # Force Miss by insane evasion
    target.set_base_value("attr_eva", 99999.0)

    payload = CombatPayload(attacker_id="a", target_id="b", seed=0.1)
    res = pipeline.execute(payload, attacker, target, target_state)

    assert not res.is_hit
    assert res.final_damage == 0.0
    assert "MISS" in res.tags

def test_pipeline_global_modifiers(pipeline, attacker, target, target_state):
    attacker.set_base_value("attr_dmg_amp", 0.5) # +50%
    target.set_base_value("attr_dmg_red", 0.2) # -20%

    # Base 50 mitigated.
    # Amp: 50 * 1.5 = 75
    # Red: 75 * 0.8 = 60

    payload = CombatPayload(attacker_id="a", target_id="b", seed=0.1)
    res = pipeline.execute(payload, attacker, target, target_state)

    assert abs(res.final_damage - 60.0) < 0.1

def test_tertiary_attribute_def_exists():
    from app.models.config_models import AttributeDef
    # Verify we can create a tertiary attribute
    a = AttributeDef(id="attr_dmg_boss", type="tertiary", name="Boss Damage")
    assert a.type == "tertiary"
