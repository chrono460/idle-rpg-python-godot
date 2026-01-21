from typing import Optional
from pydantic import BaseModel, Field
from enum import Enum
import time

class ChatChannel(str, Enum):
    GLOBAL = "GLOBAL"
    SECT = "SECT"
    DM = "DM"
    SYSTEM = "SYSTEM"
    BATTLE = "BATTLE"

class ChatMessage(BaseModel):
    """
    Represents a stored/transported chat message.
    """
    id: Optional[int] = Field(None, description="Database ID of the message.")
    sender_id: str = Field(..., description="User ID of the sender.")
    sender_name: str = Field(..., description="Display name of the sender.")
    channel: ChatChannel = Field(..., description="Target channel.")
    recipient_id: Optional[str] = Field(None, description="Recipient User ID for DM.")
    message: str = Field(..., description="Content of the message.")
    timestamp: float = Field(default_factory=time.time, description="Time the message was sent.")

class ChatPayload(BaseModel):
    """
    Payload for SEND_CHAT command from client.
    """
    channel: ChatChannel = Field(..., description="Target channel.")
    message: str = Field(..., description="Content.")
    recipient_id: Optional[str] = Field(None, description="Target user for DMs.")

class SystemChatRequest(BaseModel):
    """
    Admin request to send a system message.
    """
    message: str = Field(..., description="Content of the message.")
    channel: ChatChannel = Field(ChatChannel.SYSTEM, description="Target channel (usually SYSTEM or GLOBAL).")
    recipient_id: Optional[str] = Field(None, description="Recipient User ID if channel is DM.")
