import json
from typing import Dict, List, Union
from pathlib import Path
from pydantic import ValidationError
from app.models.config_models import GameConfig

class ConfigLoader:
    """
    Loads and validates game configuration from JSON files.
    """

    def __init__(self):
        self._config: GameConfig = GameConfig()

    @property
    def config(self) -> GameConfig:
        return self._config

    def load_from_file(self, filepath: str):
        """
        Loads configuration from a single JSON file.
        Replaces existing config.

        Args:
            filepath (str): Path to the JSON file.

        Raises:
            FileNotFoundError: If the file does not exist.
            ValidationError: If the JSON data does not match the schema.
        """
        path = Path(filepath)
        if not path.exists():
            raise FileNotFoundError(f"Configuration file not found: {filepath}")

        with open(path, 'r', encoding='utf-8') as f:
            data = json.load(f)

        try:
            self._config = GameConfig.model_validate(data)
            self._validate_skill_trees()
        except ValidationError as e:
            print(f"CRITICAL: Configuration validation failed for {filepath}")
            raise e

    def load_from_files(self, filepaths: List[str]):
        """
        Loads configuration from multiple JSON files, merges them, and validates.

        Args:
            filepaths (List[str]): List of paths to JSON files.

        Raises:
            FileNotFoundError: If a file does not exist.
            ValidationError: If the merged data does not match the schema.
        """
        merged_data = {}

        for filepath in filepaths:
            path = Path(filepath)
            if not path.exists():
                raise FileNotFoundError(f"Configuration file not found: {filepath}")

            with open(path, 'r', encoding='utf-8') as f:
                data = json.load(f)

                # Fix for root list (e.g. items.json might be a list of items)
                # We need to know what key it maps to if it's a list.
                # Heuristic: Check filename or structure.

                # Check if data is a list
                if isinstance(data, list):
                     # Try to guess key based on filename
                     fname = path.stem # items, shops, pools
                     key_map = {
                         "items": "items",
                         "shops": "shops",
                         "pools": "generation_pools",
                         "tasks": "tasks",
                         "progression": "progression",
                         "skill_trees": "skill_trees",
                         "skills": "skills",
                         "dungeons": "dungeons",
                         "dialogues": "dialogues",
                         "sects": "sects"
                         # Add mappings for crafting and affixes if they were lists (they are usually dicts in root)
                     }
                     target_key = key_map.get(fname)
                     if target_key:
                         if target_key not in merged_data:
                             merged_data[target_key] = []
                         if isinstance(merged_data[target_key], list):
                             merged_data[target_key].extend(data)
                         else:
                             print(f"WARNING: Cannot merge list from {filepath} into non-list key {target_key}")
                     else:
                         print(f"WARNING: List found in {filepath} but cannot map to config key. Ignoring.")
                     continue

                # If data is a dict, merge keys
                for key, value in data.items():
                    if key in merged_data and isinstance(merged_data[key], list) and isinstance(value, list):
                        # Merge lists (e.g. attributes, entities)
                        merged_data[key].extend(value)
                    elif key == "battle_config" and "battle_config" in merged_data:
                         # Deep merge not strictly implemented for battle_config, assume one source or overwrite
                         # But battle_config is a dict in JSON
                         if isinstance(merged_data[key], dict) and isinstance(value, dict):
                             merged_data[key].update(value)
                         else:
                             merged_data[key] = value
                    else:
                        merged_data[key] = value

        try:
            # Map top-level keys from combat_config.json if they are flattened.
            if 'damage_formula' in merged_data:
                # Wrap it into battle_config
                battle_data = {
                    k: merged_data.pop(k)
                    for k in ['base_hit_rate', 'base_crit_rate', 'base_crit_damage_multiplier',
                              'damage_formula', 'defense_formula', 'hit_chance_formula', 'crit_chance_formula']
                    if k in merged_data
                }
                if 'battle_config' not in merged_data:
                    merged_data['battle_config'] = {}
                merged_data['battle_config'].update(battle_data)

            self._config = GameConfig.model_validate(merged_data)
            self._validate_skill_trees()
        except ValidationError as e:
            print(f"CRITICAL: Configuration validation failed for merged data.")
            raise e

    def load_from_dict(self, data: Dict):
        """
        Loads configuration from a dictionary.

        Args:
            data (Dict): The configuration dictionary.
        """
        self._config = GameConfig.model_validate(data)
        self._validate_skill_trees()

    def _validate_skill_trees(self):
        """
        Validates the structure of skill trees:
        1. All parent_ids exist.
        2. No cycles (DAG).
        """
        for tree in self._config.skill_trees:
            node_map = {node.id: node for node in tree.nodes}

            # 1. Check existence of parents
            for node in tree.nodes:
                for pid in node.parent_ids:
                    if pid not in node_map:
                        raise ValueError(f"Skill Tree '{tree.id}': Node '{node.id}' refers to missing parent '{pid}'.")

            # 2. Cycle Detection (DFS)
            visited = set()
            recursion_stack = set()

            def has_cycle(node_id):
                visited.add(node_id)
                recursion_stack.add(node_id)

                for pid in node_map[node_id].parent_ids:
                    if pid in recursion_stack:
                        return True
                    if pid not in visited:
                        if has_cycle(pid):
                            return True

                recursion_stack.remove(node_id)
                return False

            # Parent IDs represent dependencies.
            # If A has parent B, then B must be unlocked before A.
            # Dependency graph: A -> B.
            # If A -> B and B -> A, then cycle.

            for node in tree.nodes:
                if node.id not in visited:
                    if has_cycle(node.id):
                        raise ValueError(f"Skill Tree '{tree.id}': Cycle detected involving node '{node.id}'.")
