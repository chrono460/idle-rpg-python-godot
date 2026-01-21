import asyncio
import time
import logging
from contextlib import asynccontextmanager
from typing import Dict, Optional
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.staticfiles import StaticFiles
from fastapi.responses import RedirectResponse
from pydantic import BaseModel

from app.ecs.world import World
from app.ecs.entity import Entity
from app.components.attribute_component import AttributeComponent
from app.components.progression_component import ProgressionComponent
from app.components.task_component import TaskTrackerComponent
from app.components.inventory_component import InventoryComponent
from app.components.equipment import EquipmentComponent
from app.components.skill_state_component import SkillStateComponent
from app.components.narrative_component import DialogueStateComponent
from app.components.sect_component import SectComponent
from app.systems.attribute_system import AttributeCalculationSystem
from app.systems.progression_system import ProgressionSystem
from app.systems.skill_book_system import SkillBookSystem
from app.systems.task_system import TaskSystem
from app.systems.economy_system import EconomySystem
from app.systems.persistence_system import PersistenceSystem
from app.systems.auction_system import AuctionSystem
from app.systems.dungeon_system import DungeonSystem
from app.systems.combat_system import CombatSystem
from app.systems.offline_system import OfflineProgressionSystem
from app.systems.equipment_system import EquipmentSystem
from app.systems.auto_save_system import AutoSaveService
from app.systems.equipment_crafting_system import EquipmentCraftingSystem
from app.systems.narrative_system import NarrativeSystem
from app.systems.sect_system import SectSystem
from app.persistence.auction_persistence import AuctionPersistence
from app.persistence.chat_persistence import ChatPersistence
from app.systems.chat_system import ChatSystem
from app.config_loader import ConfigLoader
from app.models.config_models import EntityConfig, OfflineConfig
from app.models.chat_models import SystemChatRequest, ChatMessage, ChatChannel
from app.database import db_manager
from fastapi import Depends
from app.auth import get_admin_user

# -----------------------------------------------------------------------------
# Logging Configuration
# -----------------------------------------------------------------------------

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    handlers=[logging.StreamHandler()]
)

# -----------------------------------------------------------------------------
# Game Controller / Server Logic
# -----------------------------------------------------------------------------

class GameController:
    """
    Main controller for the game server.
    Manages the ECS World, Game Loop, and Configuration.
    """
    def __init__(self):
        self.is_running = False
        self.config_loader = ConfigLoader()

        # Load multiple config files
        config_files = [
            "data/game_config.json",
            "data/combat_config.json",
            "data/progression.json",
            "data/tasks.json",
            "data/shops.json",
            "data/pools.json",
            "data/items.json",
            "data/dungeons.json",
            "data/skill_trees.json",
            "data/skills.json",
            "data/crafting.json",
            "data/affixes.json",
            "data/dialogues.json",
            "data/sects.json"
        ]
        import os
        config_files = [f for f in config_files if os.path.exists(f)]

        if config_files:
            self.config_loader.load_from_files(config_files)
        else:
             print("WARNING: No config files found.")

        # Cache item definitions for fast lookup
        self.item_map = {item.id: item for item in self.config_loader.config.items}

        self.world = World()

        # Register Systems
        self.world.add_system(AttributeCalculationSystem(self.config_loader.config))
        self.world.add_system(TaskSystem(self.config_loader.config.tasks))
        self.world.add_system(ProgressionSystem(self.config_loader.config.progression))
        self.world.add_system(SkillBookSystem(self.config_loader.config)) # Replaced SkillTreeSystem
        self.world.add_system(EconomySystem(self.config_loader.config))
        self.world.add_system(NarrativeSystem(self.config_loader.config))

        # Combat & Dungeon
        if not self.config_loader.config.battle_config:
             print("WARNING: BattleConfig not loaded properly.")

        self.combat_system = CombatSystem(self.world, self.config_loader.config.battle_config, self.config_loader.config.skills)
        self.dungeon_system = DungeonSystem(self.config_loader.config, self.combat_system)

        # Persistence & Auction
        self.persistence = PersistenceSystem()
        self.auction_persistence = AuctionPersistence()
        self.auction_system = AuctionSystem(self.config_loader.config, self.auction_persistence)

        # Equipment System
        self.equipment_system = EquipmentSystem(self.config_loader.config)
        self.world.add_system(self.equipment_system)

        # Equipment Crafting System
        self.equipment_crafting_system = EquipmentCraftingSystem(self.config_loader.config)
        self.world.add_system(self.equipment_crafting_system)

        # Sect System
        self.sect_system = SectSystem(self.config_loader.config)
        self.world.add_system(self.sect_system)

        # Chat System
        self.chat_persistence = ChatPersistence()
        self.chat_system = ChatSystem(self.chat_persistence)

        # Configurable Broadcast Interval
        self.broadcast_interval = 1.0

        # Offline System
        offline_conf = OfflineConfig(base_rate=self.config_loader.config.entities[0].initial_attributes.get("base_rate", 1.0))
        self.offline_system = OfflineProgressionSystem(offline_conf)

        # Initialize Systems that need it
        for system in self.world._systems:
            if hasattr(system, 'initialize'):
                system.initialize()

        # Bridge: Listen for event from EventBus
        self._set_bridge_listeners("DIALOGUE_EVENT")
        self._set_bridge_listeners("CHAT_HISTORY")

        # Connection Management
        self.active_connections: Dict[int, WebSocket] = {}
        self.user_entity_map: Dict[int, Entity] = {}

        # Auto Save Service
        self.auto_save_service = AutoSaveService(self)

    def _set_bridge_listeners(self, signal: str):
        def _on_event(payload: Dict):
            entity_uid = payload.pop("entity_uid")
            if not entity_uid: return

            target_user_id = None
            for uid, ent in self.user_entity_map.items():
                if str(ent.uid) == str(entity_uid):
                    target_user_id = uid
                    break

            if target_user_id is not None:
                asyncio.create_task(self._send_response(target_user_id, signal, payload))
                
        if hasattr(self.world, 'event_bus'):
            self.world.event_bus.subscribe(signal, _on_event)

    async def start_loop(self):
        print("[System] Game Loop Started")
        self.is_running = True
        self.auto_save_service.start()
        dt = 1.0 / 30.0
        broadcast_timer = 0.0

        while self.is_running:
            start_time = time.perf_counter()
            self.world.process(dt)
            broadcast_timer += dt
            if broadcast_timer >= self.broadcast_interval:
                broadcast_timer = 0
                await self.broadcast_state()
            elapsed = time.perf_counter() - start_time
            await asyncio.sleep(max(0, dt - elapsed))

    def stop_loop(self):
        self.is_running = False
        self.auto_save_service.stop()

    async def broadcast_state(self):
        if not self.active_connections:
            return

        for user_id, websocket in list(self.active_connections.items()):
            entity = self.user_entity_map.get(user_id)
            if not entity: continue

            payload = {"type": "STATE_UPDATE", "timestamp": time.time()}

            attr = self.world.get_component(entity.uid, AttributeComponent)
            if attr:
                payload["attributes"] = attr.final_values

            prog = self.world.get_component(entity.uid, ProgressionComponent)
            if prog:
                prog_dict = prog.to_dict()
                for p_conf in self.config_loader.config.progression:
                    if p_conf.stage_id == prog.current_stage_id:
                        prog_dict["requirements"] = p_conf.requirements.model_dump()
                        if p_conf.next_stage_id:
                            prog_dict["next_stage"] = p_conf.next_stage_id
                        break
                payload["progression"] = prog_dict

            try:
                inv = self.world.get_component(entity.uid, InventoryComponent)
                if inv:
                    inventory_list = []
                    for i in inv.items:
                        item_data = {"id": i["id"], "count": i["count"]}
                        item_def = self.item_map.get(i["id"])
                        if item_def:
                            item_data["name"] = item_def.name
                            if item_def.slot_type:
                                item_data["slot_type"] = item_def.slot_type
                            item_data["craftable"] = item_def.craftable
                            item_data["socketable"] = item_def.socketable
                        inventory_list.append(item_data)
                    payload["inventory"] = inventory_list
            except Exception:
                pass

            try:
                eq_snapshot = self.equipment_system.deflate_all_equipment(self.world, entity.uid)
                for slot, item_data in eq_snapshot.items():
                    item_def = self.item_map.get(item_data["id"])
                    if item_def:
                        item_data["craftable"] = item_def.craftable
                        item_data["name"] = item_def.name
                payload["equipment"] = eq_snapshot
            except Exception:
                pass

            try:
                st_comp = self.world.get_component(entity.uid, SkillStateComponent)
                if st_comp:
                    payload["skill_state"] = {
                        "skill_slots": st_comp.skill_slots,
                        "owned_books": list(st_comp.owned_books)
                    }
            except Exception:
                pass

            try:
                await websocket.send_json(payload)
            except Exception:
                pass

    async def handle_connection(self, user_id: int, websocket: WebSocket):
        if user_id == 0: return # user_id = 0 is admin
        await websocket.accept()
        self.active_connections[user_id] = websocket
        print(f"[Network] User {user_id} connected.")

        loaded_id, save_data = None, None
        try:
            result = await self.persistence.load_player(str(user_id), self.world, self.config_loader)
            if result:
                loaded_id, save_data = result
        except Exception as e:
            print(f"[Persistence] Error loading player {user_id}: {e}")

        entity = None
        if loaded_id:
             entity_uid = loaded_id
             print(f"[Game] Loaded entity {entity_uid} for user {user_id}")
             entity = self.world._entities.get(entity_uid)
             self.user_entity_map[user_id] = entity

             current_timestamp = time.time()
             gains = self.offline_system.calculate_gains(save_data.timestamp, current_timestamp, entity.uid, self.world)
             if gains:
                 print(f"[Offline] applying gains for {user_id}: {gains}")
                 self.offline_system.apply_gains(current_timestamp, entity_uid, self.world, gains)
                 await websocket.send_json({"type": "OFFLINE_GAINS", "gains": gains})

        else:
            player_config = self._get_player_config()
            if player_config:
                entity = self._create_entity_from_config(player_config)
                self.user_entity_map[user_id] = entity
                self.world.event_bus.emit("NEW_USER_LOGIN", {"entity_uid": entity.uid})
                print(f"[Game] Created new entity {entity.uid} for user {user_id}")

        if entity:
            self.world.process(0)

            attr_comp = self.world.get_component(entity.uid, AttributeComponent)
            prog_comp = self.world.get_component(entity.uid, ProgressionComponent)

            welcome_payload = {
                    "type": "WELCOME",
                    "entity_id": str(entity.uid),
                    "attributes": attr_comp.final_values if attr_comp else {},
                    "progression": prog_comp.to_dict() if prog_comp else {},
                    "equipment": self.equipment_system.deflate_all_equipment(self.world, entity.uid)
            }
            await websocket.send_json(welcome_payload)

            dialogue_comp = self.world.get_component(entity.uid, DialogueStateComponent)
            if dialogue_comp and dialogue_comp.active_dialogue:
                 dialogue_def = None
                 for d in self.config_loader.config.dialogues:
                     if d.id == dialogue_comp.active_dialogue:
                         dialogue_def = d
                         break

                 if dialogue_def:
                     print(f"[Narrative] Resuming dialogue {dialogue_def.id} for {user_id}")
                     if hasattr(self.world, 'event_bus'):
                        self.world.event_bus.emit("DIALOGUE_EVENT", {
                            "entity_uid": entity.uid,
                            "dialogue_id": dialogue_def.id,
                            "steps": [s.model_dump() for s in dialogue_def.steps]
                        })

    async def handle_disconnect(self, user_id: int):
        if user_id in self.active_connections:
            del self.active_connections[user_id]

        if user_id in self.user_entity_map:
            entity = self.user_entity_map[user_id]
            print(f"[Game] Saving entity {entity.uid} for user {user_id}")
            try:
                await self.persistence.save_player(str(user_id), entity.uid, self.world)
            except Exception as e:
                print(f"[Persistence] Error saving player {user_id}: {e}")

            self.world.delete_entity(entity.uid)
            del self.user_entity_map[user_id]
            print(f"[Game] Removed entity for user {user_id}")

    async def handle_command(self, user_id: int, data: Dict):
        cmd_type = data.get("type")
        entity = self.user_entity_map.get(user_id)
        if not entity: return

        if cmd_type == "BREAKTHROUGH":
            system = None
            for s in self.world._systems:
                if isinstance(s, ProgressionSystem):
                    system = s
                    break

            if system:
                success, msg = system.attempt_breakthrough(entity.uid)
                await self._send_response(user_id, "BREAKTHROUGH_RESULT", {"success": success, "message": msg})

        elif cmd_type == "SKILL_TREE_GET":
             trees_def = [t.model_dump() for t in self.config_loader.config.skill_trees]
             status = {}
             st_comp = self.world.get_component(entity.uid, SkillStateComponent)
             if st_comp:
                 status = {
                     "tree_progress": st_comp.tree_progress, # Updated from unlocked_nodes
                     "time_gate_starts": st_comp.time_gate_starts,
                     "skill_proficiency": st_comp.skill_proficiency,
                     "unlocked_skills": list(st_comp.unlocked_skills),
                     "active_mechanics": list(st_comp.active_mechanics),
                     "owned_books": list(st_comp.owned_books),
                     "skill_slots": st_comp.skill_slots
                 }
             await self._send_response(user_id, "SKILL_TREE_DATA", {"trees": trees_def, "status": status})

        elif cmd_type == "SKILL_TREE_UNLOCK":
            node_id = data.get("node_id")
            st_system = None
            for s in self.world._systems:
                if isinstance(s, SkillBookSystem): # Updated
                    st_system = s
                    break

            if st_system:
                try:
                    success = st_system.unlock_node(entity, node_id)
                    st_comp = self.world.get_component(entity.uid, SkillStateComponent)
                    is_time_gated = node_id in st_comp.time_gate_starts

                    msg = "Unlock started" if is_time_gated else "Unlock successful"
                    await self._send_response(user_id, "SKILL_TREE_UNLOCK_RESULT", {
                        "success": True,
                        "node_id": node_id,
                        "message": msg,
                        "is_time_gated": is_time_gated
                    })

                    status = {
                         "tree_progress": st_comp.tree_progress,
                         "time_gate_starts": st_comp.time_gate_starts
                    }
                    await self._send_response(user_id, "SKILL_TREE_UPDATE", {"status": status})

                except ValueError as e:
                     await self._send_response(user_id, "SKILL_TREE_UNLOCK_RESULT", {
                        "success": False,
                        "node_id": node_id,
                        "message": str(e)
                    })

        elif cmd_type == "SKILL_SLOT_ASSIGN":
            # NEW COMMAND for Phase 8
            slot_idx = int(data.get("slot_index", 0))
            skill_id = data.get("skill_id")
            st_system = self.world.get_system(SkillBookSystem)
            if st_system:
                try:
                    st_system.assign_skill_to_slot(entity, slot_idx, skill_id)
                    await self._send_response(user_id, "SKILL_SLOT_ASSIGN_RESULT", {"success": True, "slot_index": slot_idx, "skill_id": skill_id})
                    # Force update
                    st_comp = self.world.get_component(entity.uid, SkillStateComponent)
                    status = {"skill_slots": st_comp.skill_slots}
                    await self._send_response(user_id, "SKILL_TREE_UPDATE", {"status": status})
                except ValueError as e:
                    await self._send_response(user_id, "SKILL_SLOT_ASSIGN_RESULT", {"success": False, "message": str(e)})

        elif cmd_type == "AUCTION_GET_LISTINGS":
             listings = await self.auction_persistence.get_all_active_listings(time.time())
             serialized = []
             for l in listings:
                 data = l.model_dump()
                 if l.is_blind:
                     data["current_bid"] = 0
                     data["high_bidder_id"] = None
                     data["blind_bidders"] = []
                 serialized.append(data)

             await self._send_response(user_id, "AUCTION_LISTINGS", {"listings": serialized})

        elif cmd_type == "AUCTION_LIST":
            result = await self.auction_system.list_item(
                self.world, str(user_id), entity.uid,
                data.get("item_id"), int(data.get("count", 1)), int(data.get("price")), bool(data.get("is_bid", False))
            )
            await self._send_response(user_id, "AUCTION_LIST_RESULT", result)

        elif cmd_type == "AUCTION_BUY":
            result = await self.auction_system.buy_now(
                self.world, str(user_id), entity.uid, data.get("listing_id"), self.user_entity_map
            )
            await self._send_response(user_id, "AUCTION_BUY_RESULT", result)

        elif cmd_type == "AUCTION_BID":
            result = await self.auction_system.place_bid(
                self.world, str(user_id), entity.uid, data.get("listing_id"), int(data.get("amount")), self.user_entity_map
            )
            await self._send_response(user_id, "AUCTION_BID_RESULT", result)

        elif cmd_type == "AUCTION_BLIND_BID":
            result = await self.auction_system.place_bid(
                self.world, str(user_id), entity.uid, data.get("listing_id"), int(data.get("amount")), self.user_entity_map
            )
            await self._send_response(user_id, "AUCTION_BLIND_BID_RESULT", result)

        elif cmd_type == "SHOP_GET":
            economy = self.world.get_system(EconomySystem)
            if economy:
                items = economy.get_shop_inventory(data.get("shop_id"), current_time=time.time())
                await self._send_response(user_id, "SHOP_DATA", {"shop_id": data.get("shop_id"), "items": items})

        elif cmd_type == "SHOP_BUY":
            economy = self.world.get_system(EconomySystem)
            if economy:
                result = economy.buy_item(
                    self.world, entity.uid,
                    data.get("shop_id"),
                    int(data.get("slot_index", 0)),
                    int(data.get("count", 1)),
                    time.time()
                )
                await self._send_response(user_id, "SHOP_BUY_RESULT", result)
            else:
                 await self._send_response(user_id, "SHOP_BUY_RESULT", {"success": False, "message": "Economy System offline"})

        elif cmd_type == "SECT_INFO":
            info = self.sect_system.get_sect_info(self.world, entity.uid)
            await self._send_response(user_id, "SECT_INFO_RESULT", info)

        elif cmd_type == "SECT_JOIN":
            result = self.sect_system.join_sect(self.world, entity.uid, data.get("sect_id"))
            await self._send_response(user_id, "SECT_JOIN_RESULT", result)
            if result["success"]:
                 info = self.sect_system.get_sect_info(self.world, entity.uid)
                 await self._send_response(user_id, "SECT_INFO_RESULT", info)

        elif cmd_type == "SECT_LEAVE":
            result = self.sect_system.leave_sect(self.world, entity.uid)
            await self._send_response(user_id, "SECT_LEAVE_RESULT", result)
            if result["success"]:
                 info = self.sect_system.get_sect_info(self.world, entity.uid)
                 await self._send_response(user_id, "SECT_INFO_RESULT", info)

        elif cmd_type == "DUNGEON_GET_STAGES":
            stages = self.dungeon_system.get_dungeons()
            serialized = [s.model_dump() for s in stages]
            await self._send_response(user_id, "DUNGEON_LIST", {"dungeons": serialized})

        elif cmd_type == "DUNGEON_START":
            try:
                log = self.dungeon_system.start_dungeon(
                    self.world, entity.uid, data.get("stage_id")
                )
                await self._send_response(user_id, "COMBAT_LOG", log.model_dump())
            except ValueError as e:
                await self._send_response(user_id, "ERROR", {"message": str(e)})

        elif cmd_type == "EQUIP_ITEM":
            result = self.equipment_system.equip_item(
                self.world, entity.uid,
                data.get("item_id"),
                data.get("slot_id")
            )
            await self._send_response(user_id, "EQUIP_ITEM_RESULT", result)

            if result["success"]:
                 self.world.process(0)
                 await self.broadcast_state()

        elif cmd_type == "UNEQUIP_ITEM":
            result = self.equipment_system.unequip_item(
                self.world, entity.uid,
                data.get("slot_id")
            )
            await self._send_response(user_id, "UNEQUIP_ITEM_RESULT", result)

            if result["success"]:
                 self.world.process(0)
                 await self.broadcast_state()

        elif cmd_type == "INVENTORY_DISCARD":
            item_id = data.get("item_id")
            count = int(data.get("count", 1))

            inv = self.world.get_component(entity.uid, InventoryComponent)
            if inv:
                success = inv.remove_item(item_id, count)
                await self._send_response(user_id, "INVENTORY_DISCARD_RESULT", {
                    "success": success,
                    "item_id": item_id,
                    "remaining": inv.get_item_count(item_id)
                })
                if success:
                     await self.broadcast_state()
            else:
                 await self._send_response(user_id, "INVENTORY_DISCARD_RESULT", {"success": False, "message": "No inventory"})

        elif cmd_type == "CRAFT_ENHANCE":
            result = self.equipment_crafting_system.enhance(
                self.world, str(entity.uid), data.get("item_entity_id")
            )
            await self._send_response(user_id, "CRAFT_ENHANCE_RESULT", result)
            if result["success"]:
                 await self.broadcast_state()

        elif cmd_type == "CRAFT_REFINE":
            seed = data.get("seed", int(time.time() * 1000))
            result = self.equipment_crafting_system.refine(
                self.world, str(entity.uid), data.get("item_entity_id"), seed
            )
            await self._send_response(user_id, "CRAFT_REFINE_RESULT", result)

        elif cmd_type == "CRAFT_REFINE_CONFIRM":
            result = self.equipment_crafting_system.refine_confirm(
                self.world, str(entity.uid), data.get("item_entity_id")
            )
            await self._send_response(user_id, "CRAFT_REFINE_CONFIRM_RESULT", result)
            if result["success"]:
                 await self.broadcast_state()

        elif cmd_type == "CRAFT_REFINE_DISCARD":
            result = self.equipment_crafting_system.refine_discard(
                self.world, str(entity.uid), data.get("item_entity_id")
            )
            await self._send_response(user_id, "CRAFT_REFINE_DISCARD_RESULT", result)

        elif cmd_type == "CRAFT_SOCKET":
            result = self.equipment_crafting_system.socket(
                self.world, str(entity.uid), data.get("item_entity_id"), data.get("gem_item_id")
            )
            await self._send_response(user_id, "CRAFT_SOCKET_RESULT", result)
            if result["success"]:
                 await self.broadcast_state()

        elif cmd_type == "DIALOGUE_CHOICE":
            narrative = None
            for sys in self.world._systems:
                if isinstance(sys, NarrativeSystem):
                    narrative = sys
                    break

            if narrative:
                result = narrative.resolve_choice(
                    entity.uid,
                    data.get("dialogue_id"),
                    int(data.get("step_index", 0)),
                    int(data.get("option_index", 0))
                )
                await self._send_response(user_id, "DIALOGUE_CHOICE_RESULT", result)
                if result.get("rewards"):
                    await self.broadcast_state()

        elif cmd_type == "SEND_CHAT":
            await self.chat_system.process_chat_command(user_id, entity.uid, data, self.world, self)
            
        elif cmd_type == "CHAT_HISTORY":
            # Send Chat History
            sect_id = None
            sect_comp = self.world.get_component(entity.uid, SectComponent)
            if sect_comp:
                sect_id = sect_comp.sect_id
            
            try:
                history = await self.chat_persistence.get_recent_messages(limit=50, user_id=str(user_id), sect_id=sect_id)
                if hasattr(self.world, 'event_bus'):
                    self.world.event_bus.emit("CHAT_HISTORY", {
                        "entity_uid": entity.uid,
                        "messages": [m.model_dump() for m in history]
                    })
            except Exception as e:
                print(f"[Chat] Failed to load history: {e}")


    async def _send_response(self, user_id: int, msg_type: str, payload: Dict):
        ws = self.active_connections.get(user_id)
        if ws:
            await ws.send_json({"type": msg_type, **payload})

    def _get_player_config(self) -> Optional[EntityConfig]:
        """Helper to find a default player config."""
        for ent_conf in self.config_loader.config.entities:
            if ent_conf.config_id == "player_default":
                return ent_conf
        return None

    def _create_entity_from_config(self, config: EntityConfig) -> Entity:
        """Creates an entity from a configuration template."""
        components = []

        if "AttributeComponent" in config.components:
            attr_comp = AttributeComponent(base_values=config.initial_attributes.copy())
            components.append(attr_comp)

        if "ProgressionComponent" in config.components:
            components.append(ProgressionComponent())

        if "TaskTrackerComponent" in config.components:
            components.append(TaskTrackerComponent())

        if "InventoryComponent" in config.components:
            components.append(InventoryComponent())

        if "EquipmentComponent" in config.components:
             components.append(EquipmentComponent(slots={}))

        if "SkillStateComponent" in config.components:
             components.append(SkillStateComponent())

        if "SectComponent" in config.components:
             components.append(SectComponent())
            
        if "DialogueStateComponent" in config.components:
             components.append(DialogueStateComponent())
            
        return self.world.create_entity(*components)

# -----------------------------------------------------------------------------
# Admin Models & Endpoints
# -----------------------------------------------------------------------------

class SystemAuctionRequest(BaseModel):
    item_id: str
    count: int = 1
    price: int
    duration_hours: int = 24
    is_bid: bool = True
    is_blind: bool = False
    currency: str = "item_currency_gold"

# -----------------------------------------------------------------------------
# FastAPI App
# -----------------------------------------------------------------------------

game_controller = GameController()

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup
    await db_manager.init_tables() # Initialize DB
    loop_task = asyncio.create_task(game_controller.start_loop())
    yield
    # Shutdown
    game_controller.stop_loop()
    await loop_task
    await db_manager.close() # Close DB

app = FastAPI(lifespan=lifespan)

# Mount Static Files for Admin Panel
app.mount("/admin_panel", StaticFiles(directory="app/static", html=True), name="admin")

@app.get("/admin")
async def admin_redirect():
    return RedirectResponse(url="/admin_panel/index.html")

@app.websocket("/ws/{user_id}")
async def websocket_endpoint(websocket: WebSocket, user_id: int):
    await game_controller.handle_connection(user_id, websocket)
    try:
        while True:
            data = await websocket.receive_json()
            await game_controller.handle_command(user_id, data)
    except WebSocketDisconnect:
        await game_controller.handle_disconnect(user_id)
    except Exception as e:
        print(f"Error handling connection for {user_id}: {e}")
        await game_controller.handle_disconnect(user_id)

@app.get("/status")
def get_status():
    return {
        "online": len(game_controller.active_connections),
        "entities": len(game_controller.world._entities)
    }

@app.get("/admin/items", dependencies=[Depends(get_admin_user)])
def get_admin_items():
    items = []
    for item in game_controller.config_loader.config.items:
        items.append({"id": item.id, "name": item.name, "type": item.type})
    return {"items": items}

@app.post("/admin/auction/create", dependencies=[Depends(get_admin_user)])
async def create_admin_auction(request: SystemAuctionRequest):
    valid_ids = {i.id for i in game_controller.config_loader.config.items}
    if request.item_id not in valid_ids:
        return {"success": False, "message": f"Invalid item_id: {request.item_id}"}

    result = await game_controller.auction_system.create_system_listing(
        item_id=request.item_id,
        count=request.count,
        price=request.price,
        is_bid=request.is_bid,
        is_blind=request.is_blind,
        duration_hours=request.duration_hours,
        currency=request.currency
    )
    return result

@app.get("/admin/auctions", dependencies=[Depends(get_admin_user)])
async def get_admin_auctions():
    listings = await game_controller.auction_persistence.get_all_active_listings(time.time())
    serialized = []
    for l in listings:
        data = l.model_dump()
        serialized.append(data)
    return {"listings": serialized}

@app.get("/admin/chat/history", dependencies=[Depends(get_admin_user)])
async def get_admin_chat_history():
    messages = await game_controller.chat_persistence.get_all_messages(limit=100)
    return {"messages": [m.model_dump() for m in messages]}

@app.post("/admin/chat/send", dependencies=[Depends(get_admin_user)])
async def send_admin_chat(request: SystemChatRequest):
    # Construct a mock payload for process_chat_command or handle directly
    # Using process_chat_command requires user_id etc.
    # It's better to reuse ChatSystem logic.

    # We need to construct a ChatMessage manually or use internal helper
    msg = ChatMessage(
        sender_id="0",
        sender_name="SYSTEM",
        channel=request.channel,
        recipient_id=request.recipient_id,
        message=request.message,
        timestamp=time.time()
    )

    await game_controller.chat_system.persistence.save_message(msg)
    await game_controller.chat_system._broadcast_message(msg, game_controller.world, game_controller)

    return {"success": True, "message": "Sent"}

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=8000)
