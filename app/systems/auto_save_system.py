import asyncio
import time
import logging
from typing import TYPE_CHECKING, Dict, List, Optional

if TYPE_CHECKING:
    from app.main import GameController

class AutoSaveService:
    """
    Background service that periodically saves all connected players.
    Uses a staggered approach to avoid CPU spikes.
    """
    def __init__(self, controller: "GameController"):
        self.controller = controller
        self.is_running = False
        self._task: Optional[asyncio.Task] = None
        self.logger = logging.getLogger("AutoSaveService")

    def start(self):
        """Starts the auto-save background task."""
        if self.is_running:
            return
        self.is_running = True
        self._task = asyncio.create_task(self._run_loop())
        self.logger.info("AutoSaveService started.")

    def stop(self):
        """Stops the auto-save background task."""
        self.is_running = False
        if self._task:
            self._task.cancel()
            self._task = None
        self.logger.info("AutoSaveService stopped.")

    async def _run_loop(self):
        """
        Main loop that saves players staggered over the interval.
        Calculates delays dynamically based on the number of active users.
        """
        try:
            while self.is_running:
                interval = self.controller.config_loader.config.auto_save_interval_seconds

                # Get snapshot of active users
                # user_entity_map is Dict[int, Entity]
                # We need user_id (str) for save_player
                active_users = list(self.controller.user_entity_map.keys())
                count = len(active_users)

                if count == 0:
                    # No users, just sleep a bit and check again
                    await asyncio.sleep(5.0)
                    continue

                # Calculate delay between each user save to spread them out evenly over the interval
                # e.g., 300s interval, 300 users -> 1s delay
                # e.g., 300s interval, 1 user -> 300s delay
                # We clamp min delay to avoid saving too fast if interval is small
                delay = max(0.1, interval / count)

                self.logger.debug(f"Starting auto-save cycle. Users: {count}. Interval: {interval}s. Delay per user: {delay:.2f}s")

                cycle_start_time = time.time()

                for user_id in active_users:
                    if not self.is_running:
                        break

                    # Verify user is still connected (might have disconnected during the loop)
                    if user_id not in self.controller.user_entity_map:
                        continue

                    entity = self.controller.user_entity_map[user_id]

                    try:
                        # Perform Save
                        # We pass seed_state=None for now as we don't strictly track it per save yet
                        # (PersistenceSystem has it in Entity or we'd need to extract it)
                        # Phase 3 says we have `current_seed_state` in PlayerSaveSchema.
                        # However, PersistenceSystem extracts components. The BattleState might have seed?
                        # For now, standard save.
                        await self.controller.persistence.save_player(str(user_id), entity.uid, self.controller.world)
                        # self.logger.debug(f"Auto-saved user {user_id}")
                    except Exception as e:
                        self.logger.error(f"Failed to auto-save user {user_id}: {e}")

                    # Sleep before next user
                    await asyncio.sleep(delay)

                # If the cycle finished faster than interval (due to disconnects or whatever),
                # we technically shouldn't restart immediately if we want to strictly adhere to 'interval'.
                # But the staggered logic implies we spread 'current' users over 'interval'.
                # If we finish, we just start next cycle.
                # However, if count was 1, we slept 300s. Cycle done. Loop restarts.
                # If count was 1000, we slept 0.3s * 1000 = 300s. Cycle done.
                # So this logic naturally respects the interval.

        except asyncio.CancelledError:
            self.logger.info("AutoSaveService task cancelled.")
        except Exception as e:
            self.logger.critical(f"AutoSaveService crashed: {e}", exc_info=True)
            self.is_running = False
