from dataclasses import dataclass
from app.ecs.component import Component

@dataclass
class SectComponent(Component):
    """
    Component to store Sect membership information.
    """
    sect_id: str = ""
    rank_index: int = 0  # Index in the ranks list defined in SectDefinition
    # Contribution is stored in InventoryComponent as 'item_currency_sect_contribution'
