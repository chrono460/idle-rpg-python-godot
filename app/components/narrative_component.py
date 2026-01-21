from typing import Set, Optional, Dict, List, Any
from app.ecs.component import Component

class DialogueStateComponent(Component):
    """
    Tracks the narrative state of an entity.
    """
    def __init__(self, seen_dialogues: Optional[Set[str]] = None, active_dialogue: Optional[str] = None):
        self.seen_dialogues: Set[str] = seen_dialogues if seen_dialogues is not None else set()
        self.active_dialogue: Optional[str] = active_dialogue

    def to_dict(self) -> Dict[str, Any]:
        return {
            "seen_dialogues": list(self.seen_dialogues),
            "active_dialogue": self.active_dialogue
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'DialogueStateComponent':
        return cls(
            seen_dialogues=set(data.get("seen_dialogues", [])),
            active_dialogue=data.get("active_dialogue")
        )
