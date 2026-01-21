from typing import Any, Dict, Optional
import time
from app.models.chat_models import ChatMessage, ChatPayload, ChatChannel
from app.persistence.chat_persistence import ChatPersistence
from app.components.sect_component import SectComponent
from app.ecs.world import World

class ChatSystem:
    def __init__(self, persistence: ChatPersistence):
        self.persistence = persistence

    async def process_chat_command(self, user_id: int, entity_uid: str, data: Dict, world: World, game_controller: Any):
        """
        Processes a SEND_CHAT command.
        """
        try:
            payload = ChatPayload(**data)
        except Exception as e:
            await game_controller._send_response(user_id, "ERROR", {"message": f"Invalid chat payload: {e}"})
            return

        sender_id = str(user_id)
        # Use user_id as name for now, or fetch from config/identity if available
        sender_name = f"User {user_id}"

        # Check for Admin Commands
        if payload.message.startswith("/"):
            if await self._handle_admin_command(user_id, payload.message, game_controller):
                return
            # If not an admin command (or failed), treat as normal message or return?
            # For now, if it starts with / but isn't recognized, we treat it as text or warning.
            # Let's just let it fall through as text unless it matches specific commands.

        # Channel Logic & Validation
        final_channel = payload.channel
        final_recipient_id = payload.recipient_id

        if final_channel == ChatChannel.SECT:
            sect_comp = world.get_component(entity_uid, SectComponent)
            if not sect_comp or not sect_comp.sect_id:
                await game_controller._send_response(user_id, "ERROR", {"message": "You are not in a sect."})
                return
            # Use recipient_id to store the Sect ID for context
            final_recipient_id = sect_comp.sect_id

        elif final_channel == ChatChannel.DM:
            if not final_recipient_id:
                await game_controller._send_response(user_id, "ERROR", {"message": "DM requires a recipient."})
                return

        elif final_channel == ChatChannel.SYSTEM:
            # Only admin should send SYSTEM messages directly.
            # For now, we allow it for testing, or block it.
            # Let's block it from client-side direct usage, accessible only via /announce
            await game_controller._send_response(user_id, "ERROR", {"message": "Cannot send to SYSTEM channel directly."})
            return

        # Create Message Object
        msg = ChatMessage(
            sender_id=sender_id,
            sender_name=sender_name,
            channel=final_channel,
            recipient_id=final_recipient_id,
            message=payload.message,
            timestamp=time.time()
        )

        # Persist
        msg_id = await self.persistence.save_message(msg)
        msg.id = msg_id

        # Broadcast
        await self._broadcast_message(msg, world, game_controller)

    async def _handle_admin_command(self, user_id: int, text: str, game_controller: Any) -> bool:
        """
        Returns True if command was handled (intercepted).
        """
        parts = text.split(" ", 1)
        cmd = parts[0].lower()
        args = parts[1] if len(parts) > 1 else ""

        if cmd == "/announce":
            # Send to SYSTEM channel
            msg = ChatMessage(
                sender_id="SYSTEM",
                sender_name="SYSTEM",
                channel=ChatChannel.SYSTEM,
                message=args,
                timestamp=time.time()
            )
            await self.persistence.save_message(msg)
            await self._broadcast_message(msg, game_controller.world, game_controller)
            return True

        # Add more commands here (e.g. /kick)

        return False

    async def _broadcast_message(self, msg: ChatMessage, world: World, game_controller: Any):
        """
        Sends the message to the appropriate audience.
        """
        packet = {"type": "CHAT_MESSAGE", "message": msg.model_dump()}

        if msg.channel in [ChatChannel.GLOBAL, ChatChannel.SYSTEM, ChatChannel.BATTLE]:
            # Send to all
            for uid, ws in game_controller.active_connections.items():
                try:
                    await ws.send_json(packet)
                except:
                    pass

        elif msg.channel == ChatChannel.SECT:
            # Send to all members of the sect (including sender)
            target_sect_id = msg.recipient_id
            for uid, entity in game_controller.user_entity_map.items():
                sect_comp = world.get_component(entity.uid, SectComponent)
                if sect_comp and sect_comp.sect_id == target_sect_id:
                    ws = game_controller.active_connections.get(uid)
                    if ws:
                        try:
                            await ws.send_json(packet)
                        except:
                            pass

        elif msg.channel == ChatChannel.DM:
            # Send to Sender
            try:
                # If sender is SYSTEM, this will fail or return None, which is fine
                sender_uid = int(msg.sender_id)
                sender_ws = game_controller.active_connections.get(sender_uid)
                if sender_ws:
                    await sender_ws.send_json(packet)
            except Exception as e:
                print(f"Error sending to sender: {e}")
                pass

            # Send to Recipient (if online)
            # Recipient ID is string, connections are int keys
            try:
                recip_uid = int(msg.recipient_id)
                recip_ws = game_controller.active_connections.get(recip_uid)
                if recip_ws and recip_uid != int(msg.sender_id):
                    await recip_ws.send_json(packet)
            except Exception as e:
                print(f"Error sending to recipient: {e}")
                pass # Recipient ID not an int?
