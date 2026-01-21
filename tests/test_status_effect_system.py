import pytest
from app.ecs.world import World
from app.components.battle_components import BattleStateComponent, StatusEffect
from app.systems.status_effect_system import StatusEffectSystem

@pytest.fixture
def world():
    return World()

@pytest.fixture
def status_system():
    return StatusEffectSystem()

def test_stacking_rule_unique(status_system):
    state = BattleStateComponent(current_hp=100, max_hp=100)

    # Apply first effect
    eff1 = StatusEffect(id="poison", name="Poison", effect_type="DOT", value=10, duration=3, stacking_rule="UNIQUE")
    status_system.apply_effect(state, eff1)

    assert len(state.status_effects) == 1
    assert state.status_effects[0].duration == 3
    assert state.status_effects[0].value == 10

    # Apply duplicate
    eff2 = StatusEffect(id="poison", name="Poison", effect_type="DOT", value=15, duration=5, stacking_rule="UNIQUE")
    status_system.apply_effect(state, eff2)

    assert len(state.status_effects) == 1
    assert state.status_effects[0].duration == 5 # Refreshed
    assert state.status_effects[0].value == 15 # Overwritten value

def test_stacking_rule_stackable(status_system):
    state = BattleStateComponent(current_hp=100, max_hp=100)

    # Apply first effect
    eff1 = StatusEffect(id="bleed", name="Bleed", effect_type="DOT", value=5, duration=3, stacking_rule="STACKABLE", max_stacks=3)
    status_system.apply_effect(state, eff1)

    assert len(state.status_effects) == 1
    assert state.status_effects[0].stacks == 1

    # Apply second
    eff2 = StatusEffect(id="bleed", name="Bleed", effect_type="DOT", value=5, duration=3, stacking_rule="STACKABLE", max_stacks=3)
    status_system.apply_effect(state, eff2)

    assert len(state.status_effects) == 1
    assert state.status_effects[0].stacks == 2

    # Apply third
    status_system.apply_effect(state, eff2)
    assert state.status_effects[0].stacks == 3

    # Apply fourth (Max Stacks)
    status_system.apply_effect(state, eff2)
    assert state.status_effects[0].stacks == 3

def test_stacking_rule_independent(status_system):
    state = BattleStateComponent(current_hp=100, max_hp=100)

    # Apply first
    eff1 = StatusEffect(id="regen", name="Regen", effect_type="HOT", value=5, duration=3, stacking_rule="INDEPENDENT")
    status_system.apply_effect(state, eff1)

    # Apply second
    eff2 = StatusEffect(id="regen", name="Regen", effect_type="HOT", value=5, duration=3, stacking_rule="INDEPENDENT")
    status_system.apply_effect(state, eff2)

    assert len(state.status_effects) == 2

def test_control_flags(status_system):
    state = BattleStateComponent()
    assert not state.is_stunned

    eff = StatusEffect(id="STUN_EFFECT", name="Stun", effect_type="CONTROL", duration=1)
    status_system.apply_effect(state, eff)

    assert state.is_stunned
    assert not state.is_frozen

    eff2 = StatusEffect(id="FREEZE_RAY", name="Freeze", effect_type="CONTROL", duration=1)
    status_system.apply_effect(state, eff2)

    assert state.is_stunned
    assert state.is_frozen

def test_turn_process_expiration(status_system):
    state = BattleStateComponent(current_hp=100, max_hp=100)
    eff = StatusEffect(id="short", name="Short", effect_type="STAT_MOD", duration=1, duration_type="TURN_BASED")
    status_system.apply_effect(state, eff)

    assert len(state.status_effects) == 1

    # Turn 1
    status_system.process_turn_start("entity", state)
    # Duration becomes 0, expired
    assert len(state.status_effects) == 0

def test_dot_damage(status_system):
    state = BattleStateComponent(current_hp=100, max_hp=100)
    eff = StatusEffect(id="poison", name="Poison", effect_type="DOT", value=10, duration=2, duration_type="TURN_BASED")
    status_system.apply_effect(state, eff)

    # Note: StatusEffectSystem.process_turn_start no longer directly applies damage.
    # It returns a list of actions.
    actions = status_system.process_turn_start("entity", state)

    # Verify action returned
    assert len(actions) == 1
    assert actions[0]["type"] == "damage"
    assert actions[0]["value"] == 10

    # Manually apply damage as CombatSystem would (simplified)
    state.current_hp -= actions[0]["value"]

    assert state.current_hp == 90
    assert len(state.status_effects) == 1 # Duration 1

    actions2 = status_system.process_turn_start("entity", state)
    assert len(actions2) == 2 # 1 damage action + 1 log action (expiry)

    dmg_action = next((a for a in actions2 if a["type"] == "damage"), None)
    assert dmg_action
    state.current_hp -= dmg_action["value"]

    assert state.current_hp == 80
    assert len(state.status_effects) == 0 # Expired
