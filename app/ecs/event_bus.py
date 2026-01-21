from typing import Callable, Dict, List, Any
from collections import defaultdict

class EventBus:
    """
    A simple Event Bus for decoupled communication between systems.
    Supports subscribing to event types and emitting events with payloads.
    """

    def __init__(self):
        """Initializes the EventBus with an empty dictionary of subscribers."""
        self._subscribers: Dict[str, List[Callable[[Any], None]]] = defaultdict(list)

    def subscribe(self, event_type: str, callback: Callable[[Any], None]):
        """
        Subscribes a callback function to a specific event type.

        Args:
            event_type (str): The unique identifier for the event.
            callback (Callable[[Any], None]): The function to call when the event is emitted.
                                              It receives the event payload as an argument.
        """
        self._subscribers[event_type].append(callback)

    def emit(self, event_type: str, payload: Any = None):
        """
        Emits an event, triggering all subscribed callbacks.

        Args:
            event_type (str): The unique identifier for the event.
            payload (Any, optional): Data to pass to the subscribers. Defaults to None.
        """
        if event_type in self._subscribers:
            for callback in self._subscribers[event_type]:
                # In a more robust system, we might want to wrap this in a try-except block
                # to prevent one subscriber from breaking the loop for others.
                # However, per "Explicit Error Visibility", we let exceptions bubble up.
                callback(payload)
