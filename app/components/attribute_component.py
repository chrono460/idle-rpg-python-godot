from typing import Dict
from dataclasses import dataclass, field
from app.ecs.component import Component

@dataclass
class AttributeComponent(Component):
    """
    Component to store entity attributes.

    Attributes:
        base_values (Dict[str, float]): The base values of attributes (e.g., from stats or equipment).
        modifiers (Dict[str, float]): Temporary or permanent modifiers (e.g., buffs).
        final_values (Dict[str, float]): The calculated final values after applying formulas.
        _is_dirty (bool): Flag indicating if attributes need recalculation.
        _cached_secondary (Dict[str, float]): Cache for secondary attributes to support snapshotting.
    """
    base_values: Dict[str, float] = field(default_factory=dict)
    modifiers: Dict[str, float] = field(default_factory=dict)
    modifiers_pct: Dict[str, float] = field(default_factory=dict)
    final_values: Dict[str, float] = field(default_factory=dict)
    _is_dirty: bool = field(default=True)

    def get_value(self, attr_id: str, default: float = 0.0) -> float:
        """
        Get the final value of an attribute.

        Args:
            attr_id (str): The ID of the attribute to retrieve.
            default (float, optional): The default value to return if the attribute is missing. Defaults to 0.0.

        Returns:
            float: The final value of the attribute, or the default.
        """
        return self.final_values.get(attr_id, self.base_values.get(attr_id, default))

    def set_base_value(self, attr_id: str, value: float):
        """
        Set a base value for an attribute.

        Args:
            attr_id (str): The ID of the attribute to set.
            value (float): The base value.
        """
        if self.base_values.get(attr_id) != value:
            self.base_values[attr_id] = value
            self.mark_dirty()

    def set_modifier(self, attr_id: str, value: float, is_pct: bool = False):
        """
        Set a modifier for an attribute.
        """
        target_dict = self.modifiers_pct if is_pct else self.modifiers
        if target_dict.get(attr_id) != value:
            target_dict[attr_id] = value
            self.mark_dirty()

    def mark_dirty(self):
        """Marks the component as needing recalculation."""
        self._is_dirty = True
