import pytest
from app.ecs.entity import Entity
from app.components.attribute_component import AttributeComponent
from app.components.battle_components import BattleStateComponent, StatusEffect
from app.models.combat_models import BattleConfig, CombatPayload
from app.systems.combat_pipeline import CombatPipeline

@pytest.fixture
def battle_config():
    return BattleConfig(
        base_hit_rate=1.0,
        base_crit_rate=0.0,
        damage_formula="attacker.get('attr_atk') - target.get('attr_def')",
        defense_formula="damage",
        hit_chance_formula="1.0",
        crit_chance_formula="0.0"
    )

@pytest.fixture
def attacker_components():
    att = AttributeComponent()
    att.set_base_value("attr_atk", 50.0)
    att.set_base_value("attr_hit", 100.0)
    return att

@pytest.fixture
def target_components():
    att = AttributeComponent()
    att.set_base_value("attr_def", 10.0)
    att.set_base_value("attr_eva", 0.0)

    state = BattleStateComponent(current_hp=100.0, max_hp=100.0)
    return att, state

def test_pipeline_basic_damage(battle_config, attacker_components, target_components):
    pipeline = CombatPipeline(battle_config)
    att_attrs = attacker_components
    tar_attrs, tar_state = target_components

    payload = CombatPayload(attacker_id="att", target_id="tar", seed="test")

    result = pipeline.execute(payload, att_attrs, tar_attrs, tar_state)

    assert result.is_hit is True
    # Formula: atk (50) - def (10) = 40
    assert result.raw_damage == 40.0
    assert result.final_damage == 40.0

    assert tar_state.current_hp == 60.0 # 100 - 40

def test_pipeline_shield_absorption(battle_config, attacker_components, target_components):
    att_attrs = attacker_components
    tar_attrs, tar_state = target_components

    # Setup shield
    shield = StatusEffect(id="s1", name="Shield", effect_type="SHIELD", value=20.0, max_shield_value=20.0)
    tar_state.status_effects.append(shield)

    pipeline = CombatPipeline(battle_config)
    payload = CombatPayload(attacker_id="att", target_id="tar", seed="test")

    result = pipeline.execute(payload, att_attrs, tar_attrs, tar_state)

    # Damage 40. Shield 20.
    assert result.absorbed_by_shield == 20.0
    assert result.final_damage == 20.0
    assert tar_state.current_hp == 80.0

    # Shield logic in pipeline marks it as expired if broken
    assert shield.value <= 0
    assert shield.is_expired
    assert "SHIELD_BREAK" in result.tags

def test_pipeline_miss(battle_config, attacker_components, target_components):
    att_attrs = attacker_components
    tar_attrs, tar_state = target_components

    # Force miss via config override for this test
    battle_config.hit_chance_formula = "0.0"

    pipeline = CombatPipeline(battle_config)
    payload = CombatPayload(attacker_id="att", target_id="tar", seed="test")

    result = pipeline.execute(payload, att_attrs, tar_attrs, tar_state)
    assert result.is_hit is False
    assert result.final_damage == 0.0
    assert "MISS" in result.tags
