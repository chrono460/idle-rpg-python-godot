import pytest
from app.components.attribute_component import AttributeComponent
from app.components.battle_components import BattleStateComponent
from app.models.combat_models import BattleConfig, CombatPayload
from app.systems.combat_pipeline import CombatPipeline

@pytest.fixture
def config():
    return BattleConfig(
        defense_formula="damage * (1 - (defense / (defense + K)))",
        mitigation_k_formula="100"
    )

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
    c.set_base_value("attr_pen_phy", 0.0)
    c.set_base_value("attr_dmg_boss", 0.0)
    c.set_base_value("attr_crit_dmg", 1.5) # Default
    return c

@pytest.fixture
def target():
    c = AttributeComponent()
    c.set_base_value("attr_def", 100.0)
    c.set_base_value("attr_eva", 0.0)
    c.set_base_value("attr_crit_res", 0.0)
    c.set_base_value("attr_dmg_red", 0.0)
    c.set_base_value("attr_is_boss", 0.0)
    return c

@pytest.fixture
def target_state():
    return BattleStateComponent(current_hp=1000, max_hp=1000)

def test_pipeline_crit_damage(pipeline, attacker, target, target_state):
    attacker.set_base_value("attr_hit", 99999.0) # Force hit
    attacker.set_base_value("attr_crit", 99999.0) # Force crit
    attacker.set_base_value("attr_crit_dmg", 2.0) # 200% crit dmg

    # Base Dmg 100
    # Crit: 100 * 2.0 = 200
    # Mitigation (K=100, Def=100) -> 50%
    # Result: 100

    payload = CombatPayload(attacker_id="a", target_id="b", seed=0.1)
    res = pipeline.execute(payload, attacker, target, target_state)

    assert res.is_crit
    assert abs(res.final_damage - 100.0) < 0.1
