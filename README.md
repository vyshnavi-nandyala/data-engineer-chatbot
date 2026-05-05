# Data Engineering AI Chatbot

A production-ready AI chatbot for data engineers, powered by **Claude (Anthropic)**, **RAG (Retrieval-Augmented Generation)**, and **MCP (Model Context Protocol) tools**.

## Features

- **Chat Interface** — Dark-themed, responsive Next.js UI with streaming responses
- **RAG System** — ChromaDB vector database with 8 knowledge base documents covering Snowflake, dbt, Airflow, SQL optimization, AWS, and more
- **MCP Tools** — 6 built-in tools: code executor, SQL formatter, documentation generator, schema analyzer, error debugger, best practices checker
- **Streaming** — Word-by-word response streaming via SSE
- **Source Citations** — Shows which knowledge base documents were used
- **Context Memory** — Retains last 10 messages per session

## Quick Start

### 1. Backend

```bash
cd backend

# Create virtualenv
python -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt

# Configure environment
cp .env.example .env
# Edit .env and add your ANTHROPIC_API_KEY

# Start server (auto-ingests knowledge base on first run)
python main.py
# API available at http://localhost:8000
# Docs at http://localhost:8000/docs
```

### 2. Frontend

```bash
cd frontend

# Install dependencies
npm install

# Configure environment
cp .env.local.example .env.local
# NEXT_PUBLIC_API_URL=http://localhost:8000

# Start dev server
npm run dev
# Open http://localhost:3000
```

## Project Structure

```
data-engineer-chatbot/
├── backend/
│   ├── main.py              # FastAPI app + endpoints
│   ├── config.py            # Settings via pydantic-settings
│   ├── models.py            # Pydantic request/response models
│   ├── chat_handler.py      # Claude streaming + session memory
│   ├── rag_system.py        # Document retrieval from ChromaDB
│   ├── embeddings.py        # SentenceTransformer + ChromaDB client
│   ├── mcp_tools.py         # 6 MCP tool implementations
│   ├── knowledge_base/      # 8 markdown documents
│   │   ├── data_engineering_basics.md
│   │   ├── snowflake_guide.md
│   │   ├── dbt_best_practices.md
│   │   ├── airflow_tutorial.md
│   │   ├── sql_optimization.md
│   │   ├── aws_data_services.md
│   │   ├── pipeline_design_patterns.md
│   │   └── data_quality_guide.md
│   ├── requirements.txt
│   └── .env.example
│
└── frontend/
    ├── pages/
    │   ├── index.tsx         # Entry point
    │   ├── _app.tsx
    │   └── _document.tsx
    ├── components/
    │   ├── ChatInterface.tsx  # Main chat shell + state
    │   ├── MessageList.tsx    # Message list + empty state
    │   ├── MessageBubble.tsx  # Individual message + sources
    │   └── InputBox.tsx       # Textarea + send button
    ├── utils/
    │   ├── api.ts             # fetch/axios API calls
    │   └── messageHandler.ts  # Message types + helpers
    ├── styles/globals.css
    ├── package.json
    └── tailwind.config.js
```

## API Endpoints

| Method | Path | Description |
|--------|------|-------------|
| GET | `/health` | Health check |
| POST | `/api/chat` | Send message (streaming SSE response) |
| GET | `/api/chat/history?session_id=` | Get session history |
| DELETE | `/api/chat/history?session_id=` | Clear session history |
| GET | `/api/tools` | List available MCP tools |
| POST | `/api/tools/execute` | Execute a tool directly |

## MCP Tools

| Tool | Description |
|------|-------------|
| `code_executor` | Safely execute Python snippets in a sandbox |
| `sql_formatter` | Format and beautify SQL with best-practice suggestions |
| `documentation_generator` | Generate docstrings/comments for Python or SQL |
| `schema_analyzer` | Analyze JSON schemas or SQL DDL for issues |
| `error_debugger` | Diagnose pipeline errors with fix suggestions |
| `best_practices_checker` | Score Python/SQL against data engineering standards |

## Environment Variables

### Backend (`.env`)
```
ANTHROPIC_API_KEY=sk-ant-...
LOG_LEVEL=info
CHROMA_PERSIST_DIR=./chroma_db
EMBEDDING_MODEL=all-MiniLM-L6-v2
CLAUDE_MODEL=claude-sonnet-4-6
MAX_CONTEXT_MESSAGES=10
MAX_RETRIEVED_DOCS=5
CORS_ORIGINS=http://localhost:3000
```

### Frontend (`.env.local`)
```
NEXT_PUBLIC_API_URL=http://localhost:8000
```

## Technology Stack

**Frontend:** Next.js 14 · React 18 · TypeScript · Tailwind CSS · Framer Motion · react-markdown · react-syntax-highlighter

**Backend:** FastAPI · Python 3.11+ · Anthropic SDK · ChromaDB · SentenceTransformers · Pydantic v2

## Deployment

**Frontend → Vercel:**
```bash
cd frontend
npx vercel --prod
# Set NEXT_PUBLIC_API_URL to your backend URL
```

**Backend → Railway / Render / Fly.io:**
```bash
# Set ANTHROPIC_API_KEY and CORS_ORIGINS in platform environment variables
# Start command: uvicorn main:app --host 0.0.0.0 --port $PORT
```

## Adding Knowledge Base Documents

Drop any `.md` file into `backend/knowledge_base/`. Delete `backend/chroma_db/` and restart the server to re-ingest.
