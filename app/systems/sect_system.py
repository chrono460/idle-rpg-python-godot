from typing import Dict, Any, Optional
from uuid import UUID
from app.ecs.system import System
from app.ecs.world import World
from app.ecs.entity import Entity
from app.components.sect_component import SectComponent
from app.components.inventory_component import InventoryComponent
from app.models.config_models import GameConfig, SectDefinition

class SectSystem(System):
    """
    System to handle Sect membership, ranking, and contributions.
    """
    def __init__(self, config: GameConfig):
        self.config = config
        self.sect_map: Dict[str, SectDefinition] = {s.sect_id: s for s in config.sects}

    def process(self, dt: float):
        # Could handle daily salary or passive contribution here
        pass

    def get_sect_info(self, world: World, entity_uid: UUID) -> Dict[str, Any]:
        """
        Retrieves sect information for the entity.
        """
        try:
            sect_comp = world.get_component(entity_uid, SectComponent)
        except:
            sect_comp = None

        try:
            inv_comp = world.get_component(entity_uid, InventoryComponent)
        except:
            inv_comp = None

        result = {
            "in_sect": False,
            "sect_id": None,
            "sect_name": None,
            "rank_name": None,
            "contribution": 0,
            "available_sects": []
        }

        # Get Contribution Balance
        if inv_comp:
            result["contribution"] = inv_comp.get_item_count("item_currency_sect_contribution")

        if sect_comp and sect_comp.sect_id:
            sect_def = self.sect_map.get(sect_comp.sect_id)
            if sect_def:
                result["in_sect"] = True
                result["sect_id"] = sect_comp.sect_id
                result["sect_name"] = sect_def.name

                if 0 <= sect_comp.rank_index < len(sect_def.ranks):
                    result["rank_name"] = sect_def.ranks[sect_comp.rank_index]
                else:
                    result["rank_name"] = "Unknown"

                result["shop_id"] = sect_def.shop_id

        # Populate available sects
        for sect in self.config.sects:
            result["available_sects"].append({
                "id": sect.sect_id,
                "name": sect.name,
                "description": sect.description
            })

        return result

    def join_sect(self, world: World, entity_uid: UUID, sect_id: str) -> Dict[str, Any]:
        """
        Allows an entity to join a sect.
        """
        # Verify entity exists
        try:
            world.get_entity(entity_uid)
        except:
            return {"success": False, "message": "Entity not found"}

        sect_def = self.sect_map.get(sect_id)
        if not sect_def:
            return {"success": False, "message": "Sect not found"}

        try:
            sect_comp = world.get_component(entity_uid, SectComponent)
        except:
            sect_comp = None

        if sect_comp and sect_comp.sect_id:
            return {"success": False, "message": "Already in a sect"}

        # Add or Update Component
        if not sect_comp:
            sect_comp = SectComponent(sect_id=sect_id, rank_index=0)
            world.add_component(entity_uid, sect_comp)
        else:
            sect_comp.sect_id = sect_id
            sect_comp.rank_index = 0

        return {"success": True, "message": f"Joined {sect_def.name}", "sect_name": sect_def.name}

    def leave_sect(self, world: World, entity_uid: UUID) -> Dict[str, Any]:
        try:
            sect_comp = world.get_component(entity_uid, SectComponent)
        except:
            return {"success": False, "message": "Not in a sect"}

        if not sect_comp.sect_id:
             return {"success": False, "message": "Not in a sect"}

        sect_comp.sect_id = ""
        sect_comp.rank_index = 0

        return {"success": True, "message": "Left sect"}
