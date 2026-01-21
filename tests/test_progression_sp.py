import pytest
import time
from app.ecs.world import World
from app.components.progression_component import ProgressionComponent
from app.components.attribute_component import AttributeComponent
from app.systems.progression_system import ProgressionSystem
from app.systems.offline_system import OfflineProgressionSystem
from app.models.config_models import ProgressionConfig, ProgressionRequirements, OfflineConfig
from unittest.mock import MagicMock

# --- Fixtures ---

@pytest.fixture
def progression_configs():
    return [
        ProgressionConfig(
            stage_id="stage_1",
            name="Stage 1",
            tier_multiplier=1.0,
            next_stage_id="stage_2"
        ),
        ProgressionConfig(
            stage_id="stage_2",
            name="Stage 2",
            tier_multiplier=2.0
        )
    ]

@pytest.fixture
def world(progression_configs):
    w = World()
    sys = ProgressionSystem(progression_configs)
    w.add_system(sys)
    return w

@pytest.fixture
def entity_uid(world):
    # Create entity with components
    ent = world.create_entity(
        ProgressionComponent(current_stage_id="stage_1"),
        AttributeComponent(base_values={"attr_sp_gain_base": 10.0, "attr_sp_gain_pct": 0.0})
    )
    return ent.uid

# --- Tests ---

def test_online_sp_accumulation(world, entity_uid):
    prog_sys = next(s for s in world._systems if isinstance(s, ProgressionSystem))
    comp = world.get_component(entity_uid, ProgressionComponent)

    # Initial state
    comp.active = True
    comp.current_sp = 0.0
    comp.last_tick = time.time()

    # Simulate 10 seconds passing
    # We mock time inside process?
    # Since process uses time.time(), we can manipulate comp.last_tick to be in the past.

    past_time = time.time() - 10.0
    comp.last_tick = past_time

    # Process
    # Rate should be 10.0 * 1.0 * 1.0 = 10.0 per sec
    prog_sys.process(0)

    # Check
    # Gain should be roughly 100.0
    # Tolerance for time.time() execution
    assert 99.999 <= comp.current_sp <= 100.001
    # Check last_tick updated
    assert comp.last_tick > past_time

def test_tier_multiplier(world, entity_uid):
    prog_sys = next(s for s in world._systems if isinstance(s, ProgressionSystem))
    comp = world.get_component(entity_uid, ProgressionComponent)

    # Set to Stage 2 (Multiplier 2.0)
    comp.current_stage_id = "stage_2"

    rate = prog_sys.calculate_sp_rate(entity_uid)
    # Base 10 * Tier 2 * (1+0) = 20
    assert rate == 20.0

def test_attribute_bonus(world, entity_uid):
    prog_sys = next(s for s in world._systems if isinstance(s, ProgressionSystem))
    attr = world.get_component(entity_uid, AttributeComponent)

    # Base 10, Bonus 0.5 (50%)
    attr.base_values["attr_sp_gain_pct"] = 0.5

    rate = prog_sys.calculate_sp_rate(entity_uid)
    # Base 10 * Tier 1 * 1.5 = 15
    assert rate == 15.0

def test_offline_sp_calculation(world, entity_uid):
    config = OfflineConfig(base_rate=1.0, resource_id="gold", max_offline_time=3600)
    offline_sys = OfflineProgressionSystem(config)

    comp = world.get_component(entity_uid, ProgressionComponent)

    # Rate is 10.0/sec
    current_time = 100000.0
    last_tick = current_time - 100.0 # 100 seconds offline
    comp.last_tick = last_tick

    # Calculate
    gains = offline_sys.calculate_gains(0, current_time, entity_uid, world)

    assert "sp" in gains
    expected_sp = 100.0 * 10.0 # 1000
    assert gains["sp"] == expected_sp

    # Apply
    offline_sys.apply_gains(current_time, entity_uid, world, gains)
    assert comp.current_sp == 1000.0
    # Verify last_tick updated
    # Note: apply_gains uses time.time(), so it won't match our mocked 'current_time' (100000.0)
    # unless we mock time.time() inside the module.
    # Since we can't easily mock time.time() without patching, we assume it updates to *now*.
    # For this test to pass without mocking, we should check if it's recent (close to actual now).

    assert comp.last_tick > last_tick

def test_progression_component_persistence():
    comp = ProgressionComponent(current_stage_id="s1", current_sp=50, last_tick=123456.789)
    data = comp.to_dict()
    assert "last_tick" in data
    assert data["last_tick"] == 123456.789

    comp2 = ProgressionComponent.from_dict(data)
    assert comp2.last_tick == 123456.789
