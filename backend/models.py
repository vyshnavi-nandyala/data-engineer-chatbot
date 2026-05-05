from pydantic import BaseModel, Field
from typing import List, Optional, Dict, Any
from enum import Enum


class MessageRole(str, Enum):
    USER = "user"
    ASSISTANT = "assistant"
    SYSTEM = "system"


class Message(BaseModel):
    role: MessageRole
    content: str
    timestamp: Optional[str] = None


class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=10000)
    session_id: str = Field(default="default")
    stream: bool = Field(default=True)


class SourceDocument(BaseModel):
    title: str
    content: str
    relevance_score: float
    source: str


class ToolResult(BaseModel):
    tool_name: str
    success: bool
    result: Any
    error: Optional[str] = None


class ChatResponse(BaseModel):
    message: str
    session_id: str
    sources: List[SourceDocument] = []
    tool_results: List[ToolResult] = []
    tokens_used: Optional[int] = None


class ChatHistoryResponse(BaseModel):
    session_id: str
    messages: List[Message]
    message_count: int


class ToolExecuteRequest(BaseModel):
    tool_name: str
    parameters: Dict[str, Any] = {}


class ToolExecuteResponse(BaseModel):
    success: bool
    result: Any
    error: Optional[str] = None
    execution_time_ms: Optional[float] = None


class StreamChunk(BaseModel):
    type: str  # "token", "sources", "tool_result", "done", "error"
    content: Optional[str] = None
    sources: Optional[List[SourceDocument]] = None
    tool_results: Optional[List[ToolResult]] = None
    error: Optional[str] = None
