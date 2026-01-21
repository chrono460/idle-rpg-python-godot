import time
from typing import Dict, List, Optional
from app.ecs.system import System
from app.ecs.world import World
from app.components.skill_state_component import SkillStateComponent
from app.components.attribute_component import AttributeComponent
from app.components.inventory_component import InventoryComponent
from app.components.equipment import EquipmentComponent
from app.components.task_component import TaskTrackerComponent
from app.components.skill_book_component import SkillBookComponent
from app.models.config_models import GameConfig
from app.models.skill_tree_models import SkillNodeUnlockType, SkillNodeType

class SkillBookSystem(System):
    """
    System to manage Skill Books, Tree Progression, and Skill Assignments.
    Refactored from SkillTreeSystem.
    """

    def __init__(self, config: GameConfig):
        self.config = config
        # Optimization: O(1) lookup map for item definitions
        self._item_map = {i.id: i for i in config.items}
        self._tree_map = {tree.id: tree for tree in config.skill_trees}
        self._node_map = {}
        for tree in config.skill_trees:
            for node in tree.nodes:
                self._node_map[node.id] = (tree, node)

        # Cache for Tree ID -> Skill Book Data (Partial Bonus)
        self._book_bonus_map = {}
        for item in config.items:
            if item.skill_book_data:
                self._book_bonus_map[item.skill_book_data.tree_id] = item.skill_book_data.partial_bonus_pct

    def process(self, dt: float):
        """
        Process time-gated unlocks and inventory changes.

        Args:
            dt (float): Delta time.
        """
        current_time = time.time()
        for entity, (skill_comp,) in self.world.get_components(SkillStateComponent):
            # 1. Check Inventory Changes (Dirty Check)
            self._update_state_and_modifiers(entity, skill_comp)

            # 2. Check for completed time gates
            completed_nodes = []
            for node_id, start_time in skill_comp.time_gate_starts.items():
                tree, node = self._node_map.get(node_id, (None, None))
                if not node:
                    continue

                if current_time >= start_time + node.time_gate_seconds:
                    completed_nodes.append(node_id)

            for node_id in completed_nodes:
                self._finalize_unlock(entity, skill_comp, node_id)
                del skill_comp.time_gate_starts[node_id]

    def _update_state_and_modifiers(self, entity, skill_comp: SkillStateComponent):
        """
        Checks inventory ownership and equipment status, then updates modifiers.
        """
        needs_recalc = False

        # Check Inventory
        try:
            inv_comp = self.world.get_component(entity.uid, InventoryComponent)
            if inv_comp._version != skill_comp.last_inv_version:
                new_owned_books = set()
                for item in inv_comp.items:
                    item_id = item.get("id")
                    item_def = self._item_map.get(item_id)
                    if item_def and item_def.skill_book_data:
                        new_owned_books.add(item_def.skill_book_data.tree_id)

                skill_comp.owned_books = new_owned_books
                skill_comp.last_inv_version = inv_comp._version
                needs_recalc = True
        except Exception:
            pass

        # Check Equipment (Always check or add versioning?)
        self.update_attribute_modifiers(entity, skill_comp)


    def unlock_node(self, entity, node_id: str) -> bool:
        """
        Attempts to unlock or upgrade a node.
        """
        skill_comp = self.world.get_component(entity.uid, SkillStateComponent)
        if not skill_comp:
            raise ValueError("Entity missing SkillStateComponent")

        if node_id not in self._node_map:
            raise ValueError(f"Node {node_id} does not exist.")

        tree, node = self._node_map[node_id]

        # Verify access (Owned OR Equipped)
        has_access = False
        if tree.id in skill_comp.owned_books:
            has_access = True
        else:
            # Check Equipped
            equipped_trees = self._get_equipped_tree_ids(entity)
            if tree.id in equipped_trees:
                has_access = True

        # In strict mode we raise error.
        if not has_access:
            raise ValueError(f"Cannot access tree {tree.id} (Book not owned or equipped).")

        current_level = skill_comp.get_level(tree.id, node_id)
        if current_level >= node.max_level:
            raise ValueError(f"Node {node_id} is already at max level ({node.max_level}).")

        # 1. Check Dependencies
        for pid in node.parent_ids:
            if not skill_comp.is_unlocked(tree.id, pid):
                raise ValueError(f"Prerequisite node {pid} not unlocked.")

        # 2. Check Mutual Exclusion
        if node.mutually_exclusive_group:
            for other_node in tree.nodes:
                if (other_node.mutually_exclusive_group == node.mutually_exclusive_group and
                    other_node.id != node.id and
                    skill_comp.is_unlocked(tree.id, other_node.id)):
                    raise ValueError(f"Mutually exclusive node {other_node.id} already unlocked.")

        # 3. Check Costs
        inv_comp = None
        try:
            inv_comp = self.world.get_component(entity.uid, InventoryComponent)
        except Exception:
            pass

        if node.cost:
            if not inv_comp:
                raise ValueError(f"Entity cannot pay cost (No Inventory).")
            for item_id, amount in node.cost.items():
                if inv_comp.get_item_count(item_id) < amount:
                    raise ValueError(f"Insufficient resources: {item_id} (Need {amount}).")

        # 4. Check Proficiency
        if node.proficiency_req:
            for skill_id, req_count in node.proficiency_req.items():
                if skill_comp.skill_proficiency.get(skill_id, 0) < req_count:
                    raise ValueError(f"Proficiency requirement not met for {skill_id}.")

        # 5. Check Task
        if node.task_req:
            task_comp = None
            try:
                task_comp = self.world.get_component(entity.uid, TaskTrackerComponent)
            except Exception:
                pass
            if not task_comp or node.task_req not in task_comp.completed_tasks:
                 raise ValueError(f"Task {node.task_req} not completed.")

        # Deduct Resources
        if node.cost and inv_comp:
            for item_id, amount in node.cost.items():
                inv_comp.remove_item(item_id, amount)

        # Handle Time Gate
        if node.time_gate_seconds > 0:
            if node_id in skill_comp.time_gate_starts:
                raise ValueError("Time gate already in progress.")
            skill_comp.time_gate_starts[node_id] = time.time()
            return True

        # Immediate Unlock
        self._finalize_unlock(entity, skill_comp, node_id)
        return True

    def _finalize_unlock(self, entity, skill_comp: SkillStateComponent, node_id: str):
        """
        Applies the unlock/upgrade effects.
        """
        tree, node = self._node_map.get(node_id, (None, None))
        if not tree: return

        current = skill_comp.get_level(tree.id, node_id)
        skill_comp.set_level(tree.id, node_id, current + 1)

        if node.type == SkillNodeType.ACTIVE and node.unlock_skill_id:
            skill_comp.unlocked_skills.add(node.unlock_skill_id)

        if node.type == SkillNodeType.MECHANIC and node.mechanic_id:
            skill_comp.active_mechanics.add(node.mechanic_id)

        self.update_attribute_modifiers(entity, skill_comp)

    def _get_equipped_tree_ids(self, entity) -> set:
        """Helper to get set of tree_ids from equipped SkillBooks."""
        equipped = set()
        try:
            eq_comp = self.world.get_component(entity.uid, EquipmentComponent)
            for slot, item_uid in eq_comp.slots.items():
                if not item_uid: continue

                # Check if entity has SkillBookComponent
                if self.world.has_component(item_uid, SkillBookComponent):
                    sb = self.world.get_component(item_uid, SkillBookComponent)
                    if sb.tree_id:
                        equipped.add(sb.tree_id)
        except Exception:
            pass
        return equipped

    def update_attribute_modifiers(self, entity, skill_comp: SkillStateComponent):
        """
        Aggregates all passive stats from unlocked nodes and updates AttributeComponent.
        Calculates based on Full vs Partial bonus logic.
        """
        try:
            attr_comp = self.world.get_component(entity.uid, AttributeComponent)
        except Exception:
            return

        equipped_trees = self._get_equipped_tree_ids(entity)

        # 1. Calculate totals
        new_modifiers: Dict[str, float] = {}

        for tree_id, nodes in skill_comp.tree_progress.items():
            multiplier = 0.0

            is_equipped = tree_id in equipped_trees
            is_owned = tree_id in skill_comp.owned_books

            if is_equipped:
                multiplier = 1.0
            elif is_owned:
                multiplier = self._book_bonus_map.get(tree_id, 0.1)
            else:
                multiplier = 0.0

            if multiplier <= 0: continue

            for node_id, level in nodes.items():
                tree, node = self._node_map.get(node_id, (None, None))
                if not node or node.type != SkillNodeType.PASSIVE:
                    continue

                for attr, val in node.attributes.items():
                    bonus = (val * level) * multiplier
                    new_modifiers[attr] = new_modifiers.get(attr, 0.0) + bonus

        # 2. Update AttributeComponent
        # Remove old skill bonuses
        for attr, val in skill_comp.active_modifiers.items():
            attr_comp.set_modifier(attr, attr_comp.modifiers.get(attr, 0.0) - val)

        # Add new skill bonuses
        for attr, val in new_modifiers.items():
            attr_comp.set_modifier(attr, attr_comp.modifiers.get(attr, 0.0) + val)

        skill_comp.active_modifiers = new_modifiers

        # 3. Handle Active Skills Availability (Active Skills Locked if not equipped)

        valid_skills = set()
        # Collect all valid active skills from EQUIPPED trees
        for tree_id in equipped_trees:
            tree = self._tree_map.get(tree_id)
            if not tree: continue

            nodes = skill_comp.tree_progress.get(tree_id, {})
            for node_id, level in nodes.items():
                 # We need node def
                 _, node = self._node_map.get(node_id, (None, None))
                 if node and node.type == SkillNodeType.ACTIVE and node.unlock_skill_id:
                     valid_skills.add(node.unlock_skill_id)

        # Now check slots
        for i, skill_id in enumerate(skill_comp.skill_slots):
            if skill_id:
                # If skill is not in valid_skills (equipped trees), clear it.
                if skill_id not in valid_skills:
                    skill_comp.skill_slots[i] = None

    def assign_skill_to_slot(self, entity, slot_idx: int, skill_id: str):
        """
        Assigns an unlocked skill to a combat slot.
        """
        skill_comp = self.world.get_component(entity.uid, SkillStateComponent)

        if skill_id and skill_id not in skill_comp.unlocked_skills:
             raise ValueError("Skill not unlocked.")
         
        equipped_trees = self._get_equipped_tree_ids(entity)
        
        valid_skills = set()
        # Collect all valid active skills from EQUIPPED trees
        for tree_id in equipped_trees:
            tree = self._tree_map.get(tree_id)
            if not tree: continue

            nodes = skill_comp.tree_progress.get(tree_id, {})
            for node_id, level in nodes.items():
                 # We need node def
                 _, node = self._node_map.get(node_id, (None, None))
                 if node and node.type == SkillNodeType.ACTIVE and node.unlock_skill_id:
                     valid_skills.add(node.unlock_skill_id)

        if skill_id and skill_id not in valid_skills:
            raise ValueError("Skillbook not equipped.")

        if 0 <= slot_idx < len(skill_comp.skill_slots):
            skill_comp.skill_slots[slot_idx] = skill_id
        else:
            raise ValueError("Invalid slot index.")

    def add_proficiency(self, entity, skill_id: str, amount: int = 1):
        """
        Increases proficiency for a skill.
        """
        try:
            skill_comp = self.world.get_component(entity.uid, SkillStateComponent)
            skill_comp.skill_proficiency[skill_id] = skill_comp.skill_proficiency.get(skill_id, 0) + amount
        except Exception:
            pass
