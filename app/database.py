import aiosqlite
import os
from typing import Optional

DB_PATH = "game_save.db"

class DatabaseManager:
    """
    Manages the async SQLite connection.
    """
    def __init__(self, db_path: str = DB_PATH):
        self.db_path = db_path
        self._connection: Optional[aiosqlite.Connection] = None

    async def connect(self):
        """Establishes the SQLite connection."""
        if not self._connection:
            self._connection = await aiosqlite.connect(self.db_path)
            # Enable foreign keys if needed, though mostly using raw logic for now
            await self._connection.execute("PRAGMA foreign_keys = ON")

    async def close(self):
        """Closes the SQLite connection."""
        if self._connection:
            await self._connection.close()
            self._connection = None

    async def get_connection(self) -> aiosqlite.Connection:
        """
        Retrieves the active connection, creating one if necessary.

        Returns:
            aiosqlite.Connection: The active database connection.
        """
        if not self._connection:
            await self.connect()
        return self._connection

    async def init_tables(self):
        """Initializes the database tables if they do not exist."""
        conn = await self.get_connection()

        # Chat Messages Table
        await conn.execute("""
            CREATE TABLE IF NOT EXISTS chat_messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                sender_id TEXT NOT NULL,
                sender_name TEXT,
                channel TEXT NOT NULL,
                recipient_id TEXT,
                message TEXT NOT NULL,
                timestamp REAL NOT NULL
            )
        """)

        # Player Saves Table
        await conn.execute("""
            CREATE TABLE IF NOT EXISTS player_saves (
                user_id TEXT PRIMARY KEY,
                data TEXT NOT NULL,
                timestamp REAL NOT NULL
            )
        """)

        # Auction Listings Table
        # Added: is_blind, blind_bidders
        await conn.execute("""
            CREATE TABLE IF NOT EXISTS auction_listings (
                listing_id TEXT PRIMARY KEY,
                seller_id TEXT NOT NULL,
                item_id TEXT NOT NULL,
                item_count INTEGER NOT NULL,
                item_data TEXT,
                currency TEXT NOT NULL,
                price INTEGER NOT NULL,
                is_bid INTEGER DEFAULT 0,
                current_bid INTEGER DEFAULT 0,
                high_bidder_id TEXT,
                created_at REAL NOT NULL,
                expires_at REAL NOT NULL,
                is_blind INTEGER DEFAULT 0,
                blind_bidders TEXT DEFAULT '[]'
            )
        """)

        # Migration logic (hacky for dev): Check if columns exist, if not add them
        # In a real app we'd use Alembic or similar.
        # Here we just try to add columns and ignore error if they exist.
        try:
             await conn.execute("ALTER TABLE auction_listings ADD COLUMN is_blind INTEGER DEFAULT 0")
        except:
             pass
        try:
             await conn.execute("ALTER TABLE auction_listings ADD COLUMN blind_bidders TEXT DEFAULT '[]'")
        except:
             pass

        await conn.commit()

# Global DB Instance
db_manager = DatabaseManager()
