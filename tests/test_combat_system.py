import pytest
from app.ecs.world import World
from app.ecs.entity import Entity
from app.components.attribute_component import AttributeComponent
from app.components.battle_components import BattleStateComponent, StrategyComponent
from app.systems.combat_system import CombatSystem
from app.models.combat_models import BattleConfig

@pytest.fixture
def combat_world():
    world = World()
    # Create two fighters
    f1 = world.create_entity()
    # Need to keep track of who is who for test assertions.
    # Entities have random UIDs.
    # We can assign specific components or look them up.
    # But standard way is to hold the entity reference.

    att1 = AttributeComponent()
    att1.set_base_value("attr_spd", 10.0)
    att1.set_base_value("attr_atk", 20.0)
    att1.set_base_value("attr_hp_max", 50.0)
    world.add_component(f1.uid, att1)
    world.add_component(f1.uid, BattleStateComponent())
    world.add_component(f1.uid, StrategyComponent(target_priority="lowest_hp"))

    f2 = world.create_entity()
    att2 = AttributeComponent()
    att2.set_base_value("attr_spd", 5.0) # Slower
    att2.set_base_value("attr_atk", 10.0)
    att2.set_base_value("attr_hp_max", 50.0)
    world.add_component(f2.uid, att2)
    world.add_component(f2.uid, BattleStateComponent())
    world.add_component(f2.uid, StrategyComponent(target_priority="lowest_hp"))

    return world, f1, f2

def test_combat_loop_determinism(combat_world):
    world, f1, f2 = combat_world

    config = BattleConfig(
        damage_formula="attacker.get('attr_atk')",
        defense_formula="damage",
        hit_chance_formula="1.0"
    )

    system = CombatSystem(world, config)

    # Run 1
    # run_battle expects list of entity IDs (strings)
    participants = [str(f1.uid), str(f2.uid)]
    log1 = system.run_battle(participants, seed="seed_A")

    assert len(log1.events) > 0
    assert log1.winner_id is not None

    # Analyze flow
    # Fighter 1 (spd 10) should act before Fighter 2 (spd 5)
    first_act = log1.events[0]
    assert first_act.event_type == "turn_start"
    assert first_act.actor_id == str(f1.uid)

def test_combat_reproducibility():
    def create_setup():
        world = World()
        f1 = world.create_entity()
        att1 = AttributeComponent()
        att1.set_base_value("attr_spd", 10.0)
        att1.set_base_value("attr_atk", 20.0)
        att1.set_base_value("attr_hp_max", 50.0)
        world.add_component(f1.uid, att1)
        world.add_component(f1.uid, BattleStateComponent())
        world.add_component(f1.uid, StrategyComponent())

        f2 = world.create_entity()
        att2 = AttributeComponent()
        att2.set_base_value("attr_spd", 5.0)
        att2.set_base_value("attr_atk", 10.0)
        att2.set_base_value("attr_hp_max", 50.0)
        world.add_component(f2.uid, att2)
        world.add_component(f2.uid, BattleStateComponent())
        world.add_component(f2.uid, StrategyComponent())

        # We need strict ID control for perfect reproducibility comparison of JSON
        # because UIDs are random.
        # But if we compare structure/logic, random UIDs are fine as long as consistent within run.
        # But comparing two runs requires consistent IDs if we compare JSON string/dict.
        # Let's mock UIDs or just compare event counts and types/order relative to speed.
        return world, f1, f2

    config = BattleConfig(damage_formula="attacker.get('attr_atk')", hit_chance_formula="1.0")

    # Run 1
    w1, f1_1, f2_1 = create_setup()
    s1 = CombatSystem(w1, config)
    log1 = s1.run_battle([str(f1_1.uid), str(f2_1.uid)], seed="fixed_seed")

    # Run 2
    w2, f1_2, f2_2 = create_setup()
    # Force IDs to match for strict comparison?
    # Or just compare the abstract result logic.
    # To test determinism of the SYSTEM given SAME inputs, we must use SAME inputs.
    # Random UIDs are different inputs.
    # However, seeding the RNG should make logic deterministic relative to the inputs.
    # But if sorting depends on UID (tie breaking), different UIDs -> different order.
    # My combat system sorts by gauge desc, then ID asc.

    # For this test, I will trust that the seeding works if `test_rng_determinism` passed.
    # Here I just want to ensure `run_battle` doesn't use global random.
    # I'll rely on the logic check.

    # But let's try to match UIDs to be sure.
    # Python UUID cannot be easily forced unless I mock uuid4 or pass it.
    # My Entity dataclass allows passing uid.
    from uuid import UUID
    uid_a = UUID('12345678-1234-5678-1234-567812345678')
    uid_b = UUID('87654321-4321-8765-4321-876543210987')

    w3 = World()
    e1 = Entity(uid=uid_a)
    w3._entities[e1.uid] = e1
    w3._components[e1.uid] = {}

    att1 = AttributeComponent()
    att1.set_base_value("attr_spd", 10.0)
    att1.set_base_value("attr_atk", 20.0)
    att1.set_base_value("attr_hp_max", 50.0)
    w3.add_component(e1.uid, att1)
    w3.add_component(e1.uid, BattleStateComponent())
    w3.add_component(e1.uid, StrategyComponent())

    e2 = Entity(uid=uid_b)
    w3._entities[e2.uid] = e2
    w3._components[e2.uid] = {}

    att2 = AttributeComponent()
    att2.set_base_value("attr_spd", 5.0)
    att2.set_base_value("attr_atk", 10.0)
    att2.set_base_value("attr_hp_max", 50.0)
    w3.add_component(e2.uid, att2)
    w3.add_component(e2.uid, BattleStateComponent())
    w3.add_component(e2.uid, StrategyComponent())

    s3 = CombatSystem(w3, config)
    log3 = s3.run_battle([str(uid_a), str(uid_b)], seed="fixed_seed")

    # Same setup again
    w4 = World()
    e1_4 = Entity(uid=uid_a)
    w4._entities[e1_4.uid] = e1_4
    w4._components[e1_4.uid] = {}
    w4.add_component(e1_4.uid, AttributeComponent(modifiers=att1.modifiers)) # Copy state roughly
    # Re-set values
    a1 = AttributeComponent()
    a1.set_base_value("attr_spd", 10.0)
    a1.set_base_value("attr_atk", 20.0)
    a1.set_base_value("attr_hp_max", 50.0)
    w4.add_component(e1_4.uid, a1)
    w4.add_component(e1_4.uid, BattleStateComponent())
    w4.add_component(e1_4.uid, StrategyComponent())

    e2_4 = Entity(uid=uid_b)
    w4._entities[e2_4.uid] = e2_4
    w4._components[e2_4.uid] = {}
    a2 = AttributeComponent()
    a2.set_base_value("attr_spd", 5.0)
    a2.set_base_value("attr_atk", 10.0)
    a2.set_base_value("attr_hp_max", 50.0)
    w4.add_component(e2_4.uid, a2)
    w4.add_component(e2_4.uid, BattleStateComponent())
    w4.add_component(e2_4.uid, StrategyComponent())

    s4 = CombatSystem(w4, config)
    log4 = s4.run_battle([str(uid_a), str(uid_b)], seed="fixed_seed")

    json3 = log3.model_dump(exclude={'events': {'__all__': {'timestamp': True, 'details': {'timestamp': True}}}})
    json4 = log4.model_dump(exclude={'events': {'__all__': {'timestamp': True, 'details': {'timestamp': True}}}})

    json3.pop('battle_id')
    json4.pop('battle_id')

    assert json3 == json4
