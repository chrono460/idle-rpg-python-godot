import pytest
import asyncio
from unittest.mock import MagicMock, AsyncMock, patch
from app.systems.auto_save_system import AutoSaveService
from app.models.config_models import GameConfig

class MockConfigLoader:
    def __init__(self, interval=300):
        self.config = GameConfig(auto_save_interval_seconds=interval)

class MockController:
    def __init__(self):
        self.config_loader = MockConfigLoader(interval=1) # Fast interval for testing
        self.user_entity_map = {}
        self.world = MagicMock()
        self.persistence = AsyncMock()

@pytest.mark.asyncio
async def test_auto_save_service_lifecycle():
    """Test start and stop lifecycle."""
    controller = MockController()
    service = AutoSaveService(controller)

    assert not service.is_running
    service.start()
    assert service.is_running
    assert service._task is not None

    # Wait a bit to let it run (no users, so it sleeps)
    await asyncio.sleep(0.1)

    service.stop()
    assert not service.is_running

    # Wait for task to cancel
    try:
        await service._task
    except asyncio.CancelledError:
        pass
    except TypeError:
        # If task is None or already done
        pass

@pytest.mark.asyncio
async def test_auto_save_logic():
    """Test that it actually calls save_player for active users."""
    controller = MockController()
    # Setup 2 users
    user1_entity = MagicMock()
    user1_entity.uid = "uid_1"
    user2_entity = MagicMock()
    user2_entity.uid = "uid_2"

    controller.user_entity_map = {
        "user_1": user1_entity,
        "user_2": user2_entity
    }

    # Set interval extremely low to force multiple loops if needed,
    # but staggered delay logic calculates: delay = interval / count = 1 / 2 = 0.5s
    # So we need to wait at least ~0.6s to see both saves.
    controller.config_loader.config.auto_save_interval_seconds = 0.2
    # delay = 0.1 (min is 0.1)

    service = AutoSaveService(controller)
    service.start()

    # Wait enough time for 1 cycle (count=2, delay=0.1 each -> ~0.2s + overhead)
    await asyncio.sleep(0.4)

    service.stop()

    # Verify calls
    assert controller.persistence.save_player.call_count >= 2

    # Check arguments
    calls = controller.persistence.save_player.call_args_list
    # Should have called for user_1 and user_2
    saved_users = [c.args[0] for c in calls]
    assert "user_1" in saved_users
    assert "user_2" in saved_users

@pytest.mark.asyncio
async def test_auto_save_resilience():
    """Test error handling during save."""
    controller = MockController()
    user1 = MagicMock()
    user1.uid = "uid_1"
    controller.user_entity_map = {"user_1": user1}
    controller.config_loader.config.auto_save_interval_seconds = 0.1

    # Mock save_player to raise exception
    controller.persistence.save_player.side_effect = Exception("DB Fail")

    service = AutoSaveService(controller)
    service.start()

    await asyncio.sleep(0.2)

    # It should still be running despite the exception in the loop
    assert service.is_running
    assert not service._task.done()

    service.stop()

    # Should have tried to save
    assert controller.persistence.save_player.called
