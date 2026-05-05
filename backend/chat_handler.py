import json
import logging
from collections import defaultdict
from datetime import datetime
from typing import AsyncGenerator, Dict, List, Optional

import anthropic

from config import settings
from models import Message, MessageRole, SourceDocument, StreamChunk, ToolResult
from mcp_tools import TOOLS, execute_tool
from rag_system import retrieve_context

logger = logging.getLogger(__name__)

# In-memory session store: session_id -> List[Message]
_sessions: Dict[str, List[Message]] = defaultdict(list)

SYSTEM_PROMPT = """You are an expert AI Data Engineering Assistant with deep knowledge of:
- Data pipeline architecture and design patterns
- ETL/ELT processes and best practices
- Cloud data warehouses: Snowflake, BigQuery, Redshift, Azure Synapse
- Orchestration tools: Apache Airflow, Prefect, Dagster
- Data transformation: dbt, Spark, Pandas
- Streaming: Apache Kafka, Kinesis, Flink
- AWS data services: S3, Glue, EMR, Kinesis, Redshift
- Data quality frameworks: Great Expectations, dbt tests
- SQL optimization and query tuning
- Data modeling: star schema, snowflake schema, data vault

When answering:
1. Provide clear, actionable advice with code examples where relevant
2. Use markdown formatting with code blocks (```sql, ```python, etc.)
3. Reference best practices and explain the reasoning behind recommendations
4. If you use information from the knowledge base context, mention the relevant source
5. For complex questions, structure your answer with headers and bullet points
6. Always prioritize correctness and production-readiness

You have access to these tools (call them when helpful):
- code_executor: Execute Python code snippets
- sql_formatter: Format and optimize SQL queries
- documentation_generator: Generate code documentation
- schema_analyzer: Analyze data schemas for issues
- error_debugger: Debug pipeline errors
- best_practices_checker: Check code quality

Retrieved context from knowledge base will be provided. Use it to ground your answers."""


def get_session_messages(session_id: str) -> List[Message]:
    return _sessions[session_id]


def clear_session(session_id: str):
    _sessions[session_id] = []


def _build_anthropic_messages(
    history: List[Message],
    user_message: str,
    context: str,
) -> List[dict]:
    """Construct the messages array for the Anthropic API."""
    messages = []

    # Inject relevant context as a system-level user message before history
    if context:
        context_block = (
            f"<knowledge_base_context>\n{context}\n</knowledge_base_context>\n\n"
            f"Using the above context as reference, please answer the following question."
        )
        # Prepend to user message
        user_message_with_ctx = context_block + "\n\n" + user_message
    else:
        user_message_with_ctx = user_message

    # Include recent history (last N messages)
    max_hist = settings.max_context_messages
    for msg in history[-max_hist:]:
        messages.append({"role": msg.role.value, "content": msg.content})

    messages.append({"role": "user", "content": user_message_with_ctx})
    return messages


def _build_tools_schema() -> List[dict]:
    """Convert internal TOOLS registry to Anthropic tool_use format."""
    anthropic_tools = []
    for tool_name, tool_info in TOOLS.items():
        params_schema = {
            "type": "object",
            "properties": {},
            "required": [],
        }
        for param_name, param_desc in tool_info["parameters"].items():
            is_optional = "optional" in param_desc.lower()
            params_schema["properties"][param_name] = {
                "type": "string",
                "description": param_desc,
            }
            if not is_optional:
                params_schema["required"].append(param_name)

        anthropic_tools.append({
            "name": tool_name,
            "description": tool_info["description"],
            "input_schema": params_schema,
        })
    return anthropic_tools


async def stream_chat_response(
    user_message: str,
    session_id: str,
) -> AsyncGenerator[str, None]:
    """Stream tokens from Claude, handle tool use, and emit SSE-style JSON lines."""
    client = anthropic.Anthropic(api_key=settings.anthropic_api_key)

    history = _sessions[session_id]
    context, source_docs = retrieve_context(user_message)

    messages = _build_anthropic_messages(history, user_message, context)
    tools_schema = _build_tools_schema()

    full_response = ""
    tool_results: List[ToolResult] = []

    try:
        with client.messages.stream(
            model=settings.claude_model,
            max_tokens=4096,
            system=SYSTEM_PROMPT,
            messages=messages,
            tools=tools_schema,
        ) as stream:
            for event in stream:
                event_type = event.type  # type: ignore[attr-defined]

                if event_type == "content_block_delta":
                    delta = event.delta  # type: ignore[attr-defined]
                    if hasattr(delta, "text") and delta.text:
                        full_response += delta.text
                        chunk = StreamChunk(type="token", content=delta.text)
                        yield json.dumps(chunk.model_dump()) + "\n"

                elif event_type == "content_block_start":
                    block = event.content_block  # type: ignore[attr-defined]
                    if block.type == "tool_use":
                        # Notify client that a tool is being invoked
                        chunk = StreamChunk(
                            type="token",
                            content=f"\n\n*Executing tool: **{block.name}**...*\n\n",
                        )
                        yield json.dumps(chunk.model_dump()) + "\n"

                elif event_type == "message_delta":
                    delta = event.delta  # type: ignore[attr-defined]
                    if hasattr(delta, "stop_reason") and delta.stop_reason == "tool_use":
                        # Process tool calls from the final message
                        final_msg = stream.get_final_message()
                        for block in final_msg.content:
                            if block.type == "tool_use":
                                result = execute_tool(block.name, block.input)
                                tr = ToolResult(
                                    tool_name=block.name,
                                    success=result.get("success", False),
                                    result=result,
                                    error=result.get("error"),
                                )
                                tool_results.append(tr)

                                # Format tool result for display
                                result_text = _format_tool_result(block.name, result)
                                full_response += result_text
                                chunk = StreamChunk(type="token", content=result_text)
                                yield json.dumps(chunk.model_dump()) + "\n"

    except anthropic.AuthenticationError:
        err_msg = "Authentication failed. Please check your ANTHROPIC_API_KEY."
        chunk = StreamChunk(type="error", error=err_msg)
        yield json.dumps(chunk.model_dump()) + "\n"
        return
    except anthropic.RateLimitError:
        err_msg = "Rate limit exceeded. Please wait a moment and try again."
        chunk = StreamChunk(type="error", error=err_msg)
        yield json.dumps(chunk.model_dump()) + "\n"
        return
    except Exception as e:
        logger.exception("Error during Claude API call")
        err_msg = f"An error occurred: {str(e)}"
        chunk = StreamChunk(type="error", error=err_msg)
        yield json.dumps(chunk.model_dump()) + "\n"
        return

    # Emit sources
    if source_docs:
        chunk = StreamChunk(type="sources", sources=source_docs)
        yield json.dumps(chunk.model_dump(mode="json")) + "\n"

    # Emit tool results summary
    if tool_results:
        chunk = StreamChunk(type="tool_result", tool_results=tool_results)
        yield json.dumps(chunk.model_dump(mode="json")) + "\n"

    # Persist to session history
    _sessions[session_id].append(
        Message(role=MessageRole.USER, content=user_message, timestamp=datetime.utcnow().isoformat())
    )
    if full_response:
        _sessions[session_id].append(
            Message(role=MessageRole.ASSISTANT, content=full_response, timestamp=datetime.utcnow().isoformat())
        )

    # Done signal
    yield json.dumps(StreamChunk(type="done").model_dump()) + "\n"


def _format_tool_result(tool_name: str, result: dict) -> str:
    """Format a tool result as markdown for display in the chat."""
    if not result.get("success"):
        return f"\n\n> **Tool Error ({tool_name})**: {result.get('error', 'Unknown error')}\n\n"

    parts = [f"\n\n---\n### Tool Result: `{tool_name}`\n"]

    if tool_name == "code_executor":
        output = result.get("output", "")
        parts.append(f"```\n{output}\n```")
        if result.get("variables"):
            vars_str = "\n".join(f"- `{k}` = {v}" for k, v in result["variables"].items())
            parts.append(f"\n**Variables defined:**\n{vars_str}")

    elif tool_name == "sql_formatter":
        parts.append(f"```sql\n{result.get('formatted_sql', '')}\n```")
        if result.get("suggestions"):
            parts.append("\n**Suggestions:**")
            for s in result["suggestions"]:
                parts.append(f"- {s}")

    elif tool_name == "documentation_generator":
        parts.append(f"```\n{result.get('documentation', '')}\n```")

    elif tool_name == "schema_analyzer":
        score = result.get("score", 0)
        parts.append(f"**Schema Score: {score}/100**")
        if result.get("issues"):
            parts.append("\n**Issues:**")
            for i in result["issues"]:
                parts.append(f"- {i}")
        if result.get("recommendations"):
            parts.append("\n**Recommendations:**")
            for r in result["recommendations"]:
                parts.append(f"- {r}")

    elif tool_name == "error_debugger":
        parts.append(f"**Root Cause:** {result.get('root_cause', 'Unknown')}")
        if result.get("suggestions"):
            parts.append("\n**Suggested Fixes:**")
            for s in result["suggestions"]:
                parts.append(f"1. {s}")

    elif tool_name == "best_practices_checker":
        grade = result.get("grade", "?")
        score = result.get("score", 0)
        parts.append(f"**Grade: {grade} ({score}/100)**")
        if result.get("good_practices"):
            parts.append("\n**Good Practices Found:**")
            for g in result["good_practices"]:
                parts.append(f"- {g}")
        if result.get("violations"):
            parts.append("\n**Violations:**")
            for v in result["violations"]:
                parts.append(f"- {v}")

    else:
        parts.append(f"```json\n{json.dumps(result, indent=2, default=str)}\n```")

    parts.append("\n---\n")
    return "\n".join(parts)
