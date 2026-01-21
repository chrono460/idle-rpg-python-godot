from typing import Dict, Set, Optional, Any, List
from dataclasses import dataclass, field
from app.ecs.component import Component

@dataclass
class SkillStateComponent(Component):
    """
    Component to track the player's progress in skill trees and active combat skills.
    Refactored from SkillStateComponent to support Skill Books.

    Attributes:
        tree_progress (Dict[str, Dict[str, int]]): Map of TreeID -> NodeID -> Current Level.
        time_gate_starts (Dict[str, float]): Map of NodeID -> Timestamp (seconds) when the time gate started.
        skill_proficiency (Dict[str, int]): Map of SkillID -> Usage Count.

        skill_slots (List[Optional[str]]): List of active skill IDs assigned to combat slots (0-3).
        owned_books (Set[str]): Set of TreeIDs corresponding to Skill Books currently in inventory.

        active_modifiers (Dict[str, float]): Cache of currently active passive modifiers (attr_id -> total_bonus).
        active_mechanics (Set[str]): Set of active mechanic IDs.
        unlocked_skills (Set[str]): Set of unlocked active skill IDs (globally unlocked across all trees).

        last_inv_version (int): Internal version tracker to sync with InventoryComponent changes.
    """
    # Map of TreeID -> NodeID -> Current Level
    tree_progress: Dict[str, Dict[str, int]] = field(default_factory=dict)

    # Map of NodeID -> Timestamp (seconds) when the time gate started
    time_gate_starts: Dict[str, float] = field(default_factory=dict)

    # Map of SkillID -> Usage Count
    skill_proficiency: Dict[str, int] = field(default_factory=dict)

    # Active Combat Slots (Fixed size 4)
    skill_slots: List[Optional[str]] = field(default_factory=lambda: [None] * 4)

    # Cache of TreeIDs from books in inventory
    owned_books: Set[str] = field(default_factory=set)

    # Cache of currently active passive modifiers
    active_modifiers: Dict[str, float] = field(default_factory=dict)

    # Set of active mechanic IDs
    active_mechanics: Set[str] = field(default_factory=set)

    # Set of unlocked active skill IDs
    unlocked_skills: Set[str] = field(default_factory=set)

    # Dirty check version
    last_inv_version: int = 0

    def is_unlocked(self, tree_id: str, node_id: str) -> bool:
        """Checks if a node is unlocked in a specific tree."""
        return node_id in self.tree_progress.get(tree_id, {})

    def get_level(self, tree_id: str, node_id: str) -> int:
        """Gets the level of a specific node."""
        return self.tree_progress.get(tree_id, {}).get(node_id, 0)

    def set_level(self, tree_id: str, node_id: str, level: int):
        """Sets the level of a node."""
        if tree_id not in self.tree_progress:
            self.tree_progress[tree_id] = {}
        self.tree_progress[tree_id][node_id] = level

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "SkillStateComponent":
        """
        Custom deserialization.
        Handles legacy 'unlocked_nodes' migration if necessary, though ideally we wipe or migrate DB.
        """
        # Convert lists to sets
        active_mechanics = set(data.get("active_mechanics", []))
        unlocked_skills = set(data.get("unlocked_skills", []))
        owned_books = set(data.get("owned_books", []))

        # Handle skill_slots
        skill_slots = data.get("skill_slots", [None] * 4)
        if len(skill_slots) < 4:
            skill_slots.extend([None] * (4 - len(skill_slots)))

        # Handle tree_progress structure
        tree_progress = data.get("tree_progress", {})

        # Legacy Migration (Flattened unlocked_nodes -> tree_progress)
        # If 'unlocked_nodes' exists and 'tree_progress' is empty, we might have old data.
        # But we don't know which Tree ID a node belongs to easily without config lookup.
        # For now, we assume data is migrated or fresh.
        if "unlocked_nodes" in data and not tree_progress:
            # Simple migration attempt: put everything under "unknown_tree" or skip
            # Since this is dev, we can accept empty or partial loss if structure changed drastically.
            pass

        return cls(
            tree_progress=tree_progress,
            time_gate_starts=data.get("time_gate_starts", {}),
            skill_proficiency=data.get("skill_proficiency", {}),
            skill_slots=skill_slots,
            owned_books=owned_books,
            active_modifiers=data.get("active_modifiers", {}),
            active_mechanics=active_mechanics,
            unlocked_skills=unlocked_skills,
            last_inv_version=data.get("last_inv_version", 0)
        )
