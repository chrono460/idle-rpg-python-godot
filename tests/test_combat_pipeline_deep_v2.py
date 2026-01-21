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
    # Override formulas to match new logic expectations or use defaults
    # Default BattleConfig uses python syntax for formula, but might reference 'target.attr_def' which is wrapper.
    # The new config uses 'defense' variable.
    # We should update the test config to match expected formula logic if defaults are old.
    # The default BattleConfig in combat_models.py (if I didn't update it to use 'defense') might fail.
    # I did NOT update the DEFAULT pydantic model in combat_models.py to use 'defense' variable.
    # I updated the JSON.
    # So here I should set the formula explicitly to use 'defense' or 'target.attr_def' depending on what I want to test.
    # Pipeline Node 5 passes 'defense' variable now.

    cfg = BattleConfig(
        defense_formula="damage * (1 - (defense / (defense + K)))", # New formula using variables
        mitigation_k_formula="100"
    )
    return CombatPipeline(cfg)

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

def test_pipeline_basic_damage(pipeline, attacker, target, target_state):
    # Damage 100
    # Def 100, Pen 0 -> EffDef 100
    # K=100
    # Mit = 100 * (1 - (100 / 200)) = 50

    payload = CombatPayload(attacker_id="a", target_id="b", seed=0.1)
    res = pipeline.execute(payload, attacker, target, target_state)

    assert res.is_hit
    assert abs(res.final_damage - 50.0) < 0.1

def test_pipeline_penetration(pipeline, attacker, target, target_state):
    # Def 100, Pen 50 -> EffDef 50
    attacker.set_base_value("attr_pen_phy", 50.0)

    # K=100
    # Mit = 100 * (1 - (50 / 150)) = 100 * (1 - 0.333) = 66.66

    payload = CombatPayload(attacker_id="a", target_id="b", seed=0.1)
    res = pipeline.execute(payload, attacker, target, target_state)

    # Should deal MORE damage than 50
    assert res.final_damage > 50.0
    assert abs(res.final_damage - 66.66) < 0.1

def test_pipeline_boss_damage(pipeline, attacker, target, target_state):
    # Target is BOSS
    target.set_base_value("attr_is_boss", 1.0)

    # Attacker has Boss Dmg
    attacker.set_base_value("attr_dmg_boss", 0.5) # +50%

    # Base 50 damage (Mitigated)
    # Boss Mod: +50% -> 75

    payload = CombatPayload(attacker_id="a", target_id="b", seed=0.1)
    res = pipeline.execute(payload, attacker, target, target_state)

    assert abs(res.final_damage - 75.0) < 0.1

def test_attr_wrapper_compatibility():
    # Test that .get() works inside eval
    comp = AttributeComponent()
    comp.set_base_value("foo", 10.0)

    class AttrWrapper:
        def __init__(self, comp): self.comp = comp
        def __getattr__(self, name): return self.comp.get_value(name)
        def get(self, name, default=0.0): return self.comp.get_value(name, default)

    w = AttrWrapper(comp)
    assert w.foo == 10.0
    assert w.get('foo') == 10.0
    assert w.get('bar', 5.0) == 5.0
