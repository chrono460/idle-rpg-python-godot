import json
from typing import List, Optional, Dict, Any
import aiosqlite
import time
from app.database import db_manager
from app.models.persistence_models import AuctionListingSchema

class AuctionPersistence:
    """
    Helper for accessing Auction Listings in the DB.
    """

    async def create_listing(self, listing: AuctionListingSchema):
        conn = await db_manager.get_connection()
        item_data_json = json.dumps(listing.item_data)
        blind_bidders_json = json.dumps(listing.blind_bidders)

        await conn.execute("""
            INSERT INTO auction_listings (
                listing_id, seller_id, item_id, item_count, item_data,
                currency, price, is_bid, current_bid, high_bidder_id,
                created_at, expires_at, is_blind, blind_bidders
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            listing.listing_id,
            listing.seller_id,
            listing.item_id,
            listing.item_count,
            item_data_json,
            listing.currency,
            listing.price,
            1 if listing.is_bid else 0,
            listing.current_bid,
            listing.high_bidder_id,
            listing.created_at,
            listing.expires_at,
            1 if listing.is_blind else 0,
            blind_bidders_json
        ))
        await conn.commit()

    async def get_listing(self, listing_id: str) -> Optional[AuctionListingSchema]:
        conn = await db_manager.get_connection()
        cursor = await conn.execute("SELECT * FROM auction_listings WHERE listing_id = ?", (listing_id,))
        row = await cursor.fetchone()
        if not row:
            return None
        return self._row_to_schema(row)

    async def update_listing_bid(self, listing_id: str, new_bid: int, bidder_id: str):
        conn = await db_manager.get_connection()
        await conn.execute("""
            UPDATE auction_listings
            SET current_bid = ?, high_bidder_id = ?
            WHERE listing_id = ?
        """, (new_bid, bidder_id, listing_id))
        await conn.commit()

    async def update_blind_bid(self, listing_id: str, new_bid: int, bidder_id: str, blind_bidders_list: List[str]):
        """
        Updates a blind auction listing.
        Updates high_bidder and current_bid ONLY if new_bid > current_bid (handled by caller logic usually,
        but here we just persist what we are told).
        Also updates the blind_bidders list.
        """
        conn = await db_manager.get_connection()
        bidders_json = json.dumps(blind_bidders_list)

        await conn.execute("""
            UPDATE auction_listings
            SET current_bid = ?, high_bidder_id = ?, blind_bidders = ?
            WHERE listing_id = ?
        """, (new_bid, bidder_id, bidders_json, listing_id))
        await conn.commit()

    async def delete_listing(self, listing_id: str) -> bool:
        """
        Deletes a listing. Returns True if a row was actually deleted.
        """
        conn = await db_manager.get_connection()
        cursor = await conn.execute("DELETE FROM auction_listings WHERE listing_id = ?", (listing_id,))
        await conn.commit()
        return cursor.rowcount > 0

    async def get_all_active_listings(self, current_time: float) -> List[AuctionListingSchema]:
        conn = await db_manager.get_connection()
        cursor = await conn.execute("SELECT * FROM auction_listings WHERE expires_at > ?", (current_time,))
        rows = await cursor.fetchall()
        return [self._row_to_schema(row) for row in rows]

    def _row_to_schema(self, row: tuple) -> AuctionListingSchema:
        # row:
        # 0: listing_id
        # 1: seller_id
        # 2: item_id
        # 3: item_count
        # 4: item_data (json)
        # 5: currency
        # 6: price
        # 7: is_bid
        # 8: current_bid
        # 9: high_bidder_id
        # 10: created_at
        # 11: expires_at
        # 12: is_blind
        # 13: blind_bidders (json)

        # Handle potentially missing columns if schema upgrade failed silently (shouldn't happen with our DB init)
        is_blind = False
        blind_bidders = []

        if len(row) > 12:
            is_blind = bool(row[12])
        if len(row) > 13:
             if row[13]:
                try:
                    blind_bidders = json.loads(row[13])
                except:
                    blind_bidders = []

        return AuctionListingSchema(
            listing_id=row[0],
            seller_id=row[1],
            item_id=row[2],
            item_count=row[3],
            item_data=json.loads(row[4]) if row[4] else {},
            currency=row[5],
            price=row[6],
            is_bid=bool(row[7]),
            current_bid=row[8],
            high_bidder_id=row[9],
            created_at=row[10],
            expires_at=row[11],
            is_blind=is_blind,
            blind_bidders=blind_bidders
        )
