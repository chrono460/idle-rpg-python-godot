import pytest
from unittest.mock import MagicMock
from app.systems.dungeon_system import DungeonSystem
from app.systems.combat_system import CombatSystem
from app.models.config_models import GameConfig, EntityConfig, DungeonStageDef
from app.models.combat_models import CombatLog
from app.ecs.world import World
from app.components.attribute_component import AttributeComponent
from app.components.battle_components import BattleStateComponent

# Mock Config
def create_mock_config():
    config = GameConfig()
    config.entities = [
        EntityConfig(config_id="monster_slime", name="Slime", initial_attributes={"attr_hp_max": 10}, components=["AttributeComponent", "BattleStateComponent"])
    ]
    config.dungeons = [
        DungeonStageDef(id="stage_test", name="Test Stage", boss_entity_id="monster_slime")
    ]
    return config

def test_get_dungeons():
    config = create_mock_config()
    combat_sys = MagicMock(spec=CombatSystem)
    dungeon_sys = DungeonSystem(config, combat_sys)

    stages = dungeon_sys.get_dungeons()
    assert len(stages) == 1
    assert stages[0].id == "stage_test"

def test_start_dungeon_success():
    config = create_mock_config()
    world = World()

    # Create Player
    player = world.create_entity(
        AttributeComponent(base_values={"attr_hp_max": 100}),
        BattleStateComponent()
    )

    # Mock Combat System
    combat_sys = MagicMock(spec=CombatSystem)
    combat_sys.run_battle.return_value = CombatLog(
        battle_id="test_battle",
        seed="test_seed",
        participants=[str(player.uid), "enemy_uid"],
        winner_id=str(player.uid),
        events=[]
    )

    dungeon_sys = DungeonSystem(config, combat_sys)

    # Run
    log = dungeon_sys.start_dungeon(world, player.uid, "stage_test")

    # Verify
    assert log.battle_id == "test_battle"
    assert combat_sys.run_battle.called

    # Check if enemy was spawned and then deleted
    # Since run_battle is mocked, we can't check internal world state during the call,
    # but we can check if world entity count is 1 (player only) after return.
    assert len(world._entities) == 1

def test_start_dungeon_invalid_stage():
    config = create_mock_config()
    world = World()
    combat_sys = MagicMock(spec=CombatSystem)
    dungeon_sys = DungeonSystem(config, combat_sys)

    player = world.create_entity()

    with pytest.raises(ValueError) as excinfo:
        dungeon_sys.start_dungeon(world, player.uid, "invalid_stage")
    assert "not found" in str(excinfo.value)

def test_start_dungeon_missing_enemy_config():
    config = create_mock_config()
    # Break config by removing enemy
    config.entities = []

    world = World()
    player = world.create_entity(AttributeComponent(), BattleStateComponent())
    combat_sys = MagicMock(spec=CombatSystem)
    dungeon_sys = DungeonSystem(config, combat_sys)

    with pytest.raises(ValueError) as excinfo:
        dungeon_sys.start_dungeon(world, player.uid, "stage_test")
    assert "Enemy config" in str(excinfo.value)
