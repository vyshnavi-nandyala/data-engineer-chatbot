import logging
import time
from contextlib import asynccontextmanager
from datetime import datetime

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse

from config import settings
from chat_handler import (
    clear_session,
    get_session_messages,
    stream_chat_response,
)
from embeddings import embedding_manager
from models import (
    ChatHistoryResponse,
    ChatRequest,
    Message,
    MessageRole,
    ToolExecuteRequest,
    ToolExecuteResponse,
)
from mcp_tools import TOOLS, execute_tool
from rag_system import ingest_knowledge_base

# ---------------------------------------------------------------------------
# Logging setup
# ---------------------------------------------------------------------------
logging.basicConfig(
    level=getattr(logging, settings.log_level.upper(), logging.INFO),
    format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Lifespan (startup / shutdown)
# ---------------------------------------------------------------------------
@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("Starting Data Engineering Chatbot API...")
    embedding_manager.initialize()
    ingest_knowledge_base()
    logger.info(f"Knowledge base has {embedding_manager.get_collection_count()} chunks")
    logger.info("API ready")
    yield
    logger.info("Shutting down...")


# ---------------------------------------------------------------------------
# App
# ---------------------------------------------------------------------------
app = FastAPI(
    title="Data Engineering Chatbot API",
    description="AI-powered data engineering assistant with RAG and MCP tools",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ---------------------------------------------------------------------------
# Request logging middleware
# ---------------------------------------------------------------------------
@app.middleware("http")
async def log_requests(request: Request, call_next):
    start = time.time()
    response = await call_next(request)
    duration = (time.time() - start) * 1000
    logger.info(f"{request.method} {request.url.path} → {response.status_code} ({duration:.1f}ms)")
    return response


# ---------------------------------------------------------------------------
# Health check
# ---------------------------------------------------------------------------
@app.get("/health")
async def health():
    return {
        "status": "healthy",
        "timestamp": datetime.utcnow().isoformat(),
        "kb_chunks": embedding_manager.get_collection_count(),
        "model": settings.claude_model,
    }


# ---------------------------------------------------------------------------
# Chat endpoints
# ---------------------------------------------------------------------------
@app.post("/api/chat")
async def chat(request: ChatRequest):
    """Send a message and receive a streaming response (SSE-style JSON lines)."""
    if not settings.anthropic_api_key:
        raise HTTPException(status_code=500, detail="ANTHROPIC_API_KEY is not configured")

    async def event_generator():
        async for chunk in stream_chat_response(request.message, request.session_id):
            yield chunk

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )


@app.get("/api/chat/history", response_model=ChatHistoryResponse)
async def get_history(session_id: str = "default"):
    """Get conversation history for a session."""
    messages = get_session_messages(session_id)
    return ChatHistoryResponse(
        session_id=session_id,
        messages=messages,
        message_count=len(messages),
    )


@app.delete("/api/chat/history")
async def delete_history(session_id: str = "default"):
    """Clear conversation history for a session."""
    clear_session(session_id)
    return {"success": True, "message": f"History cleared for session '{session_id}'"}


# ---------------------------------------------------------------------------
# Tools endpoints
# ---------------------------------------------------------------------------
@app.get("/api/tools")
async def list_tools():
    """List all available MCP tools."""
    return {"tools": list(TOOLS.values())}


@app.post("/api/tools/execute", response_model=ToolExecuteResponse)
async def run_tool(request: ToolExecuteRequest):
    """Execute a specific MCP tool directly."""
    result = execute_tool(request.tool_name, request.parameters)
    return ToolExecuteResponse(
        success=result.get("success", False),
        result=result,
        error=result.get("error"),
        execution_time_ms=result.get("execution_time_ms"),
    )


# ---------------------------------------------------------------------------
# Dev entry point
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)
