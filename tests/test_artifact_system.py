import pytest
from unittest.mock import MagicMock
from app.ecs.world import World
from app.ecs.entity import Entity
from app.components.artifact_component import ArtifactComponent
from app.components.battle_components import BattleStateComponent
from app.systems.artifact_system import ArtifactSystem
from app.utils.seeded_rng import SeededRNG

@pytest.fixture
def world():
    return World()

@pytest.fixture
def rng():
    return SeededRNG("test_seed")

def test_process_tick_interval_trigger(world, rng):
    # Setup
    sys = ArtifactSystem(world)

    # Owner
    owner = world.create_entity(BattleStateComponent(current_hp=100, max_hp=100))
    # Enemy
    enemy = world.create_entity(BattleStateComponent(current_hp=100, max_hp=100))

    # Artifact
    art_comp = ArtifactComponent(
        owner_id=str(owner.uid),
        trigger_type="interval",
        trigger_value=2.0,
        skill_id="skill_test",
        target_type="enemy_random"
    )
    artifact = world.create_entity(art_comp)

    battle_entities = [owner, enemy]
    artifacts = [artifact]

    # Tick 1.0s (Not enough)
    actions = sys.process_tick(1.0, artifacts, battle_entities, rng)
    assert len(actions) == 0
    assert art_comp.accumulated_time == 1.0

    # Tick 1.0s (Trigger)
    actions = sys.process_tick(1.0, artifacts, battle_entities, rng)
    assert len(actions) == 1
    assert art_comp.accumulated_time == 0.0 # Reset

    action = actions[0]
    assert action["type"] == "cast_skill"
    assert action["source_artifact_uid"] == str(artifact.uid)
    assert action["owner_uid"] == str(owner.uid)
    assert action["target_uid"] == str(enemy.uid)
    assert action["skill_id"] == "skill_test"

def test_process_event_turn_start(world, rng):
    # Setup
    sys = ArtifactSystem(world)

    # Owner
    owner = world.create_entity(BattleStateComponent(current_hp=100, max_hp=100))
    # Enemy
    enemy = world.create_entity(BattleStateComponent(current_hp=100, max_hp=100))

    # Artifact
    art_comp = ArtifactComponent(
        owner_id=str(owner.uid),
        trigger_type="turn_start",
        skill_id="skill_test",
        target_type="enemy_random"
    )
    artifact = world.create_entity(art_comp)

    battle_entities = [owner, enemy]
    artifacts = [artifact]

    # Event: Owner Turn Start
    actions = sys.process_event("turn_start", {"actor_id": str(owner.uid)}, artifacts, battle_entities, rng)
    assert len(actions) == 1
    assert actions[0]["type"] == "cast_skill"

    # Event: Enemy Turn Start (Should not trigger)
    actions = sys.process_event("turn_start", {"actor_id": str(enemy.uid)}, artifacts, battle_entities, rng)
    assert len(actions) == 0

def test_owner_dead_no_trigger(world, rng):
    sys = ArtifactSystem(world)

    # Dead Owner
    owner = world.create_entity(BattleStateComponent(current_hp=0, max_hp=100, is_dead=True))
    enemy = world.create_entity(BattleStateComponent(current_hp=100, max_hp=100))

    art_comp = ArtifactComponent(
        owner_id=str(owner.uid),
        trigger_type="interval",
        trigger_value=1.0,
        skill_id="skill_test"
    )
    artifact = world.create_entity(art_comp)

    # Tick
    actions = sys.process_tick(2.0, [artifact], [owner, enemy], rng)
    assert len(actions) == 0
