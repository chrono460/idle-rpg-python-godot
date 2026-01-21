from dataclasses import dataclass
from app.ecs.component import Component

@dataclass
class SkillBookComponent(Component):
    """
    Component attached to an instantiated Skill Book entity (when equipped).
    Stores the tree_id for easy lookup by SkillBookSystem.
    """
    tree_id: str = ""
    partial_bonus_pct: float = 0.0
