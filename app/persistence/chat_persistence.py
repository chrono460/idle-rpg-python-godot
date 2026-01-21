from typing import List, Optional
from app.database import db_manager
from app.models.chat_models import ChatMessage, ChatChannel

class ChatPersistence:
    """
    Handles saving and retrieving chat messages from SQLite.
    """

    async def save_message(self, message: ChatMessage) -> int:
        """
        Saves a chat message to the database.
        Returns the new row ID.
        """
        conn = await db_manager.get_connection()
        cursor = await conn.execute(
            """
            INSERT INTO chat_messages (sender_id, sender_name, channel, recipient_id, message, timestamp)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                message.sender_id,
                message.sender_name,
                message.channel.value,
                message.recipient_id,
                message.message,
                message.timestamp
            )
        )
        await conn.commit()
        return cursor.lastrowid

    async def get_recent_messages(self, limit: int = 50, user_id: Optional[str] = None, sect_id: Optional[str] = None) -> List[ChatMessage]:
        """
        Retrieves recent messages relevant to the user.
        Logic:
        - GLOBAL: All
        - SYSTEM: All
        - BATTLE: All (simplified for now, or filter if we tracked battle IDs)
        - SECT: If matching sect_id (Not strictly enforced in basic query unless we store sect_id in msg,
                 but typically we filter by channel=SECT and verify if user is allowed to see it.
                 Actually, for simplicity, we might need to store 'context_id' in DB for SECT/BATTLE to filter properly.
                 But the requirement is just 'Sect channels'.
                 Let's assume for now we filter in memory or fetch all public + user specific DMs).

        Refined Logic:
        Select where:
           channel IN ('GLOBAL', 'SYSTEM', 'BATTLE')
           OR (channel = 'DM' AND (recipient_id = ? OR sender_id = ?))
           OR (channel = 'SECT') -- Optimization: For now fetch all sect msgs and filter, or skip history for sect if too complex without sect_id column.

           Actually, to do it right, I should probably add `context_id` to the schema (Sect ID, Battle ID).
           But since I didn't add it, I'll rely on the fact that 'SECT' channel messages are stored.
           If I want to show history of 'SECT' channel to a user, I need to know *which* sect they are in,
           and the message must act as being 'tagged' with that sect.

           Wait, if I don't store the Sect ID in the message, I can't know which sect a historic message belongs to.
           I must add `context_id` or similar to the schema, or rely on `recipient_id` to store the Sect ID for SECT channel.

           Decision: Use `recipient_id` to store Sect ID when channel is SECT.

        """
        conn = await db_manager.get_connection()

        # Build query
        # We want:
        # 1. Global/System/Battle messages
        # 2. DMs where user is sender or recipient
        # 3. Sect messages where recipient_id (used as sect_id) matches user's sect_id

        query = """
            SELECT id, sender_id, sender_name, channel, recipient_id, message, timestamp
            FROM chat_messages
            WHERE channel IN ('GLOBAL', 'SYSTEM', 'BATTLE')
        """
        params = []

        if user_id:
            query += " OR (channel = 'DM' AND (sender_id = ? OR recipient_id = ?))"
            params.extend([user_id, user_id])

        if sect_id:
            query += " OR (channel = 'SECT' AND recipient_id = ?)"
            params.append(sect_id)

        query += f" ORDER BY timestamp DESC LIMIT {limit}"

        async with conn.execute(query, tuple(params)) as cursor:
            rows = await cursor.fetchall()

        messages = []
        for row in reversed(rows): # Reverse to get chronological order
            messages.append(ChatMessage(
                id=row[0],
                sender_id=row[1],
                sender_name=row[2],
                channel=ChatChannel(row[3]),
                recipient_id=row[4],
                message=row[5],
                timestamp=row[6]
            ))

        return messages

    async def get_all_messages(self, limit: int = 100) -> List[ChatMessage]:
        """
        Retrieves all recent messages (Admin View).
        """
        conn = await db_manager.get_connection()
        query = """
            SELECT id, sender_id, sender_name, channel, recipient_id, message, timestamp
            FROM chat_messages
            ORDER BY timestamp DESC LIMIT ?
        """
        async with conn.execute(query, (limit,)) as cursor:
            rows = await cursor.fetchall()

        messages = []
        # No reverse here? Usually admin log is newest first.
        # But consistency with other method (oldest first) might be good for chat view.
        # However, for a "History Log" table, Newest First is usually better.
        # I'll keep it Newest First (Desc) for the Admin Table.
        for row in rows:
            messages.append(ChatMessage(
                id=row[0],
                sender_id=row[1],
                sender_name=row[2],
                channel=ChatChannel(row[3]),
                recipient_id=row[4],
                message=row[5],
                timestamp=row[6]
            ))
        return messages
