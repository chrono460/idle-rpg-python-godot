import pytest
from app.systems.combat_pipeline import CombatPipeline
from app.models.combat_models import CombatPayload, BattleConfig
from app.components.attribute_component import AttributeComponent
from app.components.battle_components import BattleStateComponent, StatusEffect

@pytest.fixture
def config():
    return BattleConfig()

@pytest.fixture
def pipeline(config):
    return CombatPipeline(config)

@pytest.fixture
def attacker():
    c = AttributeComponent()
    c.final_values["attr_atk"] = 100.0
    c.final_values["attr_hit"] = 100.0
    c.final_values["attr_crit"] = 0.0
    c.final_values["attr_luc"] = 10.0
    return c

@pytest.fixture
def target():
    c = AttributeComponent()
    c.final_values["attr_hp_max"] = 1000.0
    c.final_values["attr_def"] = 50.0
    c.final_values["attr_eva"] = 0.0
    c.final_values["attr_crit_res"] = 0.0
    return c

@pytest.fixture
def target_state():
    c = BattleStateComponent()
    c.max_hp = 1000.0
    c.current_hp = 1000.0
    return c

def test_true_damage(pipeline, attacker, target, target_state):
    payload = CombatPayload(
        attacker_id="attacker",
        target_id="target",
        seed=1,
        damage_type="physical",
        true_damage_amount=50.0
    )

    # Mitigation will reduce physical dmg (100 atk vs 50 def -> ~66 dmg)
    # True damage should be added raw.

    result = pipeline.execute(payload, attacker, target, target_state)
    assert result.final_damage >= 50.0
    assert "MISS" not in result.tags

def test_execute_damage(pipeline, attacker, target, target_state):
    # Set HP low for execute
    target_state.current_hp = 100.0 # 10%

    payload = CombatPayload(
        attacker_id="attacker",
        target_id="target",
        seed=1,
        damage_type="physical",
        execute_threshold=0.2 # 20%
    )

    result = pipeline.execute(payload, attacker, target, target_state)
    assert "EXECUTE" in result.tags
    assert result.final_damage > 1000.0 # Massive damage

def test_elemental_bonus(pipeline, attacker, target, target_state):
    attacker.final_values["attr_dmg_fire"] = 0.5 # +50%
    target.final_values["attr_res_fire"] = 0.2 # -20%

    payload = CombatPayload(
        attacker_id="attacker",
        target_id="target",
        seed=1,
        damage_type="fire"
    )

    # Raw = 100. EleMod = 1 + 0.5 - 0.2 = 1.3.
    # Dmg = 130.
    # Def = 50 (Magic def default 0 but code uses attr_def_mag for fire).
    # target.attr_def_mag is 0. So no mitigation.
    # Final should be 130.

    result = pipeline.execute(payload, attacker, target, target_state)
    assert result.raw_damage == 100.0
    # Mitigation check: def_mag is 0.
    # effective_def = 0.
    # mitigated = dmg * (1 - 0) = dmg.
    assert abs(result.final_damage - 130.0) < 0.1

def test_lifesteal_reflect(pipeline, attacker, target, target_state):
    attacker.final_values["attr_lifesteal"] = 0.1
    target.final_values["attr_reflect"] = 0.2

    payload = CombatPayload(
        attacker_id="attacker",
        target_id="target",
        seed=1,
        damage_type="physical"
    )

    result = pipeline.execute(payload, attacker, target, target_state)
    assert result.lifesteal_amount == result.final_damage * 0.1
    assert result.reflect_amount == result.final_damage * 0.2

def test_pen_pct(pipeline, attacker, target, target_state):
    attacker.final_values["attr_pen_phy_pct"] = 0.5 # Ignore 50% def
    target.final_values["attr_def"] = 100.0

    payload = CombatPayload(
        attacker_id="attacker",
        target_id="target",
        seed=1,
        damage_type="physical"
    )

    # EffDef = 100 * (1 - 0.5) = 50.
    # K = 100.
    # Mitigation = 50 / (50 + 100) = 1/3 = 0.333.
    # Dmg = 100 * (1 - 0.333) = 66.66.

    result = pipeline.execute(payload, attacker, target, target_state)
    # Without PenPct: Def=100. Mit = 100/200 = 0.5. Dmg = 50.
    assert result.mitigated_damage > 55.0 # Should be higher than 50
