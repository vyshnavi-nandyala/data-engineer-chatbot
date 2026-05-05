import ast
import io
import json
import logging
import re
import sys
import textwrap
import time
import traceback
from contextlib import redirect_stdout, redirect_stderr
from typing import Any, Dict

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Tool registry
# ---------------------------------------------------------------------------

TOOLS: Dict[str, Dict] = {
    "code_executor": {
        "name": "code_executor",
        "description": "Execute Python code snippets safely and return output",
        "parameters": {
            "code": "string — Python code to execute",
        },
    },
    "sql_formatter": {
        "name": "sql_formatter",
        "description": "Format and beautify SQL queries",
        "parameters": {
            "sql": "string — SQL query to format",
            "dialect": "string (optional) — SQL dialect: snowflake, postgres, mysql, bigquery",
        },
    },
    "documentation_generator": {
        "name": "documentation_generator",
        "description": "Generate documentation for Python functions, classes, or SQL queries",
        "parameters": {
            "code": "string — code to document",
            "language": "string — 'python' or 'sql'",
        },
    },
    "schema_analyzer": {
        "name": "schema_analyzer",
        "description": "Analyze a JSON schema or DDL and suggest improvements",
        "parameters": {
            "schema": "string — JSON schema or SQL CREATE TABLE DDL",
            "format": "string — 'json' or 'sql'",
        },
    },
    "error_debugger": {
        "name": "error_debugger",
        "description": "Debug data pipeline errors and suggest fixes",
        "parameters": {
            "error": "string — error message or traceback",
            "context": "string (optional) — additional context about the pipeline",
        },
    },
    "best_practices_checker": {
        "name": "best_practices_checker",
        "description": "Check Python or SQL code against data engineering best practices",
        "parameters": {
            "code": "string — code to check",
            "language": "string — 'python' or 'sql'",
        },
    },
}


# ---------------------------------------------------------------------------
# Individual tool implementations
# ---------------------------------------------------------------------------

def _execute_code(code: str) -> Dict[str, Any]:
    """Safe Python code executor with output capture."""
    # Syntax check first
    try:
        ast.parse(code)
    except SyntaxError as e:
        return {"success": False, "error": f"Syntax error: {e}", "output": ""}

    # Block dangerous operations
    blocked = [
        "import os", "import sys", "import subprocess",
        "__import__", "open(", "exec(", "eval(",
        "shutil", "socket", "requests",
    ]
    for b in blocked:
        if b in code:
            return {
                "success": False,
                "error": f"Blocked operation detected: '{b}'. Sandbox only allows safe computations.",
                "output": "",
            }

    stdout_buf = io.StringIO()
    stderr_buf = io.StringIO()
    result_locals: Dict[str, Any] = {}

    try:
        with redirect_stdout(stdout_buf), redirect_stderr(stderr_buf):
            exec(  # noqa: S102
                compile(code, "<sandbox>", "exec"),
                {"__builtins__": {
                    "print": print, "len": len, "range": range, "enumerate": enumerate,
                    "zip": zip, "map": map, "filter": filter, "sorted": sorted,
                    "list": list, "dict": dict, "set": set, "tuple": tuple,
                    "int": int, "float": float, "str": str, "bool": bool,
                    "round": round, "abs": abs, "min": min, "max": max, "sum": sum,
                    "type": type, "isinstance": isinstance, "repr": repr,
                    "True": True, "False": False, "None": None,
                }},
                result_locals,
            )
        stdout = stdout_buf.getvalue()
        stderr = stderr_buf.getvalue()
        output = stdout or "(no output)"
        if stderr:
            output += f"\nSTDERR:\n{stderr}"
        return {"success": True, "output": output, "variables": {
            k: repr(v) for k, v in result_locals.items() if not k.startswith("_")
        }}
    except Exception:
        return {"success": False, "error": traceback.format_exc(), "output": ""}


def _format_sql(sql: str, dialect: str = "generic") -> Dict[str, Any]:
    """Basic SQL formatter (keyword capitalisation + indentation)."""
    keywords = [
        "SELECT", "FROM", "WHERE", "JOIN", "LEFT JOIN", "RIGHT JOIN", "INNER JOIN",
        "FULL OUTER JOIN", "ON", "GROUP BY", "ORDER BY", "HAVING", "LIMIT", "OFFSET",
        "UNION", "UNION ALL", "INTERSECT", "EXCEPT", "WITH", "AS", "CASE", "WHEN",
        "THEN", "ELSE", "END", "AND", "OR", "NOT", "IN", "NOT IN", "EXISTS",
        "BETWEEN", "LIKE", "IS NULL", "IS NOT NULL", "DISTINCT", "INSERT INTO",
        "UPDATE", "DELETE FROM", "CREATE TABLE", "DROP TABLE", "ALTER TABLE",
        "PARTITION BY", "OVER", "ROWS BETWEEN", "UNBOUNDED PRECEDING",
        "CURRENT ROW", "FOLLOWING",
    ]

    formatted = sql.strip()

    # Uppercase keywords
    for kw in sorted(keywords, key=len, reverse=True):
        pattern = re.compile(r"\b" + re.escape(kw) + r"\b", re.IGNORECASE)
        formatted = pattern.sub(kw, formatted)

    # Add newlines before major clauses
    major = ["SELECT", "FROM", "WHERE", "GROUP BY", "ORDER BY", "HAVING",
             "LEFT JOIN", "RIGHT JOIN", "INNER JOIN", "FULL OUTER JOIN", "JOIN",
             "UNION ALL", "UNION", "WITH"]
    for clause in major:
        formatted = re.sub(r"\s+" + clause + r"\s+", f"\n{clause} ", formatted)
        formatted = re.sub(r"^" + clause + r"\s+", f"{clause} ", formatted, flags=re.MULTILINE)

    # Indent continuation lines
    lines = formatted.splitlines()
    result_lines = []
    for line in lines:
        stripped = line.strip()
        if not stripped:
            continue
        if any(stripped.startswith(k) for k in major):
            result_lines.append(stripped)
        else:
            result_lines.append("    " + stripped)

    formatted = "\n".join(result_lines)

    suggestions = []
    if "select *" in sql.lower():
        suggestions.append("Avoid SELECT * — specify only the columns you need")
    if re.search(r"\bwhere\b.*\bor\b", sql.lower()):
        suggestions.append("OR conditions can prevent index usage — consider UNION ALL")
    if "not in" in sql.lower():
        suggestions.append("NOT IN with subqueries can be slow if the subquery returns NULLs — prefer NOT EXISTS")

    return {
        "success": True,
        "formatted_sql": formatted,
        "dialect": dialect,
        "suggestions": suggestions,
    }


def _generate_documentation(code: str, language: str = "python") -> Dict[str, Any]:
    """Generate documentation hints for code."""
    lines = code.strip().splitlines()
    doc_parts = []

    if language == "python":
        # Extract function/class signatures
        for i, line in enumerate(lines):
            stripped = line.strip()
            if stripped.startswith("def ") or stripped.startswith("async def "):
                func_name = re.search(r"def\s+(\w+)\s*\((.*?)\)", stripped)
                if func_name:
                    name = func_name.group(1)
                    params = func_name.group(2)
                    doc_parts.append(f"""def {name}({params}):
    \"\"\"
    [Brief one-line description of what {name} does.]

    Args:
{chr(10).join(f'        {p.strip()}: [Description]' for p in params.split(',') if p.strip() and p.strip() != 'self')}

    Returns:
        [Return type and description]

    Raises:
        ValueError: [When/why this is raised]

    Example:
        >>> result = {name}(...)
        >>> print(result)
    \"\"\"
    ...""")
        if not doc_parts:
            doc_parts.append("# Module-level docstring\n\"\"\"\n[Module description]\n\nThis module provides...\n\"\"\"")

    elif language == "sql":
        doc_parts.append(f"""-- ============================================================
-- Query: [Name of this query]
-- Author: [Your name]
-- Date: [YYYY-MM-DD]
-- Description:
--   [What this query does and why]
--
-- Parameters:
--   [List any date ranges, filters, or other variable inputs]
--
-- Output:
--   [Describe the columns and what they represent]
--
-- Notes:
--   [Performance considerations, known limitations, dependencies]
-- ============================================================

{code}""")

    return {
        "success": True,
        "documentation": "\n\n".join(doc_parts),
        "language": language,
    }


def _analyze_schema(schema: str, fmt: str = "json") -> Dict[str, Any]:
    """Analyze a schema and produce recommendations."""
    issues = []
    recommendations = []

    if fmt == "json":
        try:
            parsed = json.loads(schema)
            fields = parsed.get("fields", parsed.get("properties", {}))
            if isinstance(fields, dict):
                for field_name, field_def in fields.items():
                    if isinstance(field_def, dict):
                        if not field_def.get("description"):
                            issues.append(f"Field '{field_name}' is missing a description")
                        ftype = field_def.get("type", "")
                        if ftype == "string" and not field_def.get("maxLength"):
                            recommendations.append(f"Consider adding maxLength to string field '{field_name}'")
        except json.JSONDecodeError as e:
            return {"success": False, "error": f"Invalid JSON: {e}"}

    elif fmt == "sql":
        # Basic DDL analysis
        upper_schema = schema.upper()
        if "VARCHAR" in upper_schema and "NOT NULL" not in upper_schema:
            issues.append("Some VARCHAR columns may need NOT NULL constraints")
        if "PRIMARY KEY" not in upper_schema:
            issues.append("No PRIMARY KEY defined — consider adding a surrogate key")
        if "INDEX" not in upper_schema and "KEY" not in upper_schema:
            recommendations.append("Consider adding indexes on frequently queried columns")
        if "TIMESTAMP" not in upper_schema and "DATETIME" not in upper_schema:
            recommendations.append("Consider adding created_at/updated_at audit columns")
        if "TEXT" in upper_schema:
            recommendations.append("TEXT columns can't be indexed efficiently — use VARCHAR with length limit")

    return {
        "success": True,
        "format": fmt,
        "issues": issues,
        "recommendations": recommendations,
        "score": max(0, 100 - len(issues) * 15 - len(recommendations) * 5),
    }


def _debug_error(error: str, context: str = "") -> Dict[str, Any]:
    """Analyze error messages and suggest fixes."""
    error_lower = error.lower()
    suggestions = []
    root_cause = "Unknown error — review full stack trace"

    # Pattern matching for common data engineering errors
    if "keyerror" in error_lower:
        key_match = re.search(r"KeyError: ['\"](.+?)['\"]", error)
        key = key_match.group(1) if key_match else "unknown"
        root_cause = f"Missing dictionary key: '{key}'"
        suggestions = [
            f"Use df.get('{key}') or dict.get('{key}', default) to handle missing keys safely",
            "Check if the column/key exists with: 'key' in df.columns",
            "Print df.columns to see available columns",
        ]
    elif "column not found" in error_lower or "ambiguous column" in error_lower:
        root_cause = "SQL column reference error"
        suggestions = [
            "Use table aliases to qualify ambiguous column names: SELECT t.column_name",
            "Verify column names with: DESCRIBE table or SELECT * FROM information_schema.columns",
            "Check for typos in column names (case-sensitive in some databases)",
        ]
    elif "memory" in error_lower or "oom" in error_lower:
        root_cause = "Out of memory error"
        suggestions = [
            "Process data in chunks: use pandas chunksize parameter or Spark partitions",
            "Filter data earlier in the pipeline before loading into memory",
            "Use Dask or Spark for large datasets instead of pandas",
            "Select only needed columns to reduce memory footprint",
        ]
    elif "connection" in error_lower or "timeout" in error_lower:
        root_cause = "Database/network connection issue"
        suggestions = [
            "Check database connection string and credentials",
            "Verify network connectivity and firewall rules",
            "Implement retry logic with exponential backoff",
            "Check if the database service is running and accessible",
        ]
    elif "duplicate" in error_lower or "unique constraint" in error_lower:
        root_cause = "Duplicate key or unique constraint violation"
        suggestions = [
            "Check source data for duplicates: SELECT key, COUNT(*) GROUP BY key HAVING COUNT(*) > 1",
            "Use INSERT ... ON CONFLICT DO UPDATE (Postgres) or MERGE (Snowflake/SQL Server)",
            "Add deduplication step before loading: df.drop_duplicates(subset=['key_column'])",
            "Use dbt incremental model with unique_key to handle upserts",
        ]
    elif "permission" in error_lower or "access denied" in error_lower:
        root_cause = "Insufficient database permissions"
        suggestions = [
            "Grant required permissions: GRANT SELECT ON table TO user",
            "Check IAM roles for cloud services (S3, Redshift, Snowflake)",
            "Verify the service account has the correct roles",
        ]
    elif "schema" in error_lower or "type mismatch" in error_lower:
        root_cause = "Schema or data type mismatch"
        suggestions = [
            "Cast data to the correct type before loading: CAST(column AS INTEGER)",
            "Verify source and target schema compatibility",
            "Handle null values before casting: COALESCE(CAST(col AS INT), 0)",
            "Use schema evolution features in Delta Lake / Iceberg",
        ]

    return {
        "success": True,
        "root_cause": root_cause,
        "suggestions": suggestions,
        "additional_context": context if context else None,
    }


def _check_best_practices(code: str, language: str = "python") -> Dict[str, Any]:
    """Check code against data engineering best practices."""
    violations = []
    good_practices = []

    if language == "python":
        # Anti-patterns
        if "select *" in code.lower():
            violations.append("Avoid SELECT * — fetches unnecessary data")
        if "pd.read_csv" in code and "chunksize" not in code and "dtype" not in code:
            violations.append("Reading CSV without dtype specification can cause type inference issues and memory problems")
        if ".iterrows()" in code:
            violations.append("Avoid iterrows() — use vectorized pandas operations or apply() instead")
        if "except:" in code and "except Exception" not in code:
            violations.append("Bare except clause catches all exceptions including KeyboardInterrupt — use 'except Exception:'")
        if "print(" in code and "logging" not in code:
            violations.append("Use logging module instead of print() for production code")
        if "time.sleep" in code:
            violations.append("Avoid sleep() in pipelines — use proper retry mechanisms with tenacity or backoff")

        # Good practices
        if "logging" in code:
            good_practices.append("Good: Using logging module")
        if "try:" in code and "except" in code:
            good_practices.append("Good: Error handling is present")
        if "def " in code:
            good_practices.append("Good: Code is organized into functions")
        if '"""' in code or "'''" in code:
            good_practices.append("Good: Docstrings are present")

    elif language == "sql":
        upper = code.upper()
        if "SELECT *" in upper:
            violations.append("Avoid SELECT * — specify column names explicitly")
        if "NOT IN" in upper:
            violations.append("NOT IN can return unexpected results with NULLs — prefer NOT EXISTS")
        if "OR" in upper and "WHERE" in upper:
            violations.append("OR in WHERE can prevent index usage — consider UNION ALL instead")
        if re.search(r"WHERE.*YEAR\(|WHERE.*MONTH\(|WHERE.*UPPER\(", upper):
            violations.append("Functions on filtered columns prevent index usage — use sargable predicates")
        if "LIMIT" in upper or "SAMPLE" in upper:
            good_practices.append("Good: Using LIMIT/SAMPLE for query exploration")
        if "WITH " in upper:
            good_practices.append("Good: Using CTEs for readability")
        if "QUALIFY" in upper:
            good_practices.append("Good: Using QUALIFY for window function filtering (Snowflake)")

    return {
        "success": True,
        "language": language,
        "violations": violations,
        "good_practices": good_practices,
        "score": max(0, 100 - len(violations) * 15),
        "grade": "A" if len(violations) == 0 else "B" if len(violations) <= 1 else "C" if len(violations) <= 3 else "D",
    }


# ---------------------------------------------------------------------------
# Public dispatch function
# ---------------------------------------------------------------------------

def execute_tool(tool_name: str, parameters: Dict[str, Any]) -> Dict[str, Any]:
    """Dispatch a tool call and return structured result."""
    start = time.time()

    if tool_name not in TOOLS:
        return {
            "success": False,
            "error": f"Unknown tool '{tool_name}'. Available tools: {', '.join(TOOLS.keys())}",
        }

    try:
        if tool_name == "code_executor":
            result = _execute_code(parameters.get("code", ""))
        elif tool_name == "sql_formatter":
            result = _format_sql(parameters.get("sql", ""), parameters.get("dialect", "generic"))
        elif tool_name == "documentation_generator":
            result = _generate_documentation(parameters.get("code", ""), parameters.get("language", "python"))
        elif tool_name == "schema_analyzer":
            result = _analyze_schema(parameters.get("schema", ""), parameters.get("format", "json"))
        elif tool_name == "error_debugger":
            result = _debug_error(parameters.get("error", ""), parameters.get("context", ""))
        elif tool_name == "best_practices_checker":
            result = _check_best_practices(parameters.get("code", ""), parameters.get("language", "python"))
        else:
            result = {"success": False, "error": "Tool not implemented"}
    except Exception as e:
        logger.exception(f"Tool '{tool_name}' raised an exception")
        result = {"success": False, "error": str(e)}

    result["execution_time_ms"] = round((time.time() - start) * 1000, 1)
    return result
