import logging
from datetime import UTC, datetime
from typing import Any

from langchain_core.tools import tool

logger = logging.getLogger(__name__)


@tool
def web_search(query: str) -> dict[str, Any]:
    """
    Search the web for information using DuckDuckGo Lite.
    Useful for answering questions about current events, facts, or fetching live data.
    """
    try:
        from urllib.parse import urlencode

        from security.egress import safe_fetch

        url = "https://en.wikipedia.org/w/api.php?" + urlencode(
            {
                "action": "query",
                "list": "search",
                "srsearch": query[:500],
                "format": "json",
            }
        )
        import json

        status_code, _, body, _ = safe_fetch(
            url, allowlist={"en.wikipedia.org"}, max_bytes=256_000, timeout=5
        )
        if status_code != 200:
            return {
                "status": "error",
                "error": "Search provider returned an unsuccessful response.",
            }
        items = json.loads(body).get("query", {}).get("search", [])[:3]
        return {
            "status": "success",
            "results": [
                {
                    "title": str(item.get("title", ""))[:500],
                    "body": str(item.get("snippet", ""))[:2000],
                    "href": "https://en.wikipedia.org/wiki/"
                    + str(item.get("title", "")).replace(" ", "_"),
                }
                for item in items
            ],
        }
    except Exception:  # noqa: BLE001
        return {
            "status": "error",
            "error": "Search denied or failed by outbound policy.",
        }


@tool
def calculate(expression: str) -> dict[str, Any]:
    """
    Evaluate a mathematical expression.
    Supports basic arithmetic (+, -, *, /) and parentheses.
    Use this instead of doing math in your head to avoid mistakes.
    Example expression: "25 * (4.5 + 1.2)"
    """
    try:
        import ast
        import operator

        if len(expression) > 512 or "**" in expression:
            return {"status": "error", "error": "Expression exceeds arithmetic limits."}

        allowed_operators = {
            ast.Add: operator.add,
            ast.Sub: operator.sub,
            ast.Mult: operator.mul,
            ast.Div: operator.truediv,
            ast.USub: operator.neg,
        }

        def _eval(node):
            if isinstance(node, ast.Num):
                return node.n
            elif isinstance(node, ast.BinOp):
                return allowed_operators[type(node.op)](
                    _eval(node.left), _eval(node.right)
                )
            elif isinstance(node, ast.UnaryOp):
                return allowed_operators[type(node.op)](_eval(node.operand))
            else:
                raise TypeError(
                    f"Unsupported mathematical expression element: {type(node)}"
                )

        # Parse and evaluate safely
        result = _eval(ast.parse(expression, mode="eval").body)
        return {"status": "success", "expression": expression, "result": float(result)}
    except Exception as e:  # noqa: BLE001
        return {"status": "error", "error": f"Invalid expression: {e!s}"}


@tool
def get_current_datetime(timezone_str: str = "UTC") -> dict[str, Any]:
    """
    Get the current date and time.
    """
    try:
        now = datetime.now(UTC)
        return {
            "status": "success",
            "utc_iso": now.isoformat(),
            "formatted": now.strftime("%Y-%m-%d %H:%M:%S UTC"),
        }
    except Exception as e:  # noqa: BLE001
        return {"status": "error", "error": str(e)}


@tool
def fetch_url_content(url: str) -> dict[str, Any]:
    """
    Fetch the raw text content from a specific URL.
    Useful for reading articles, documentation, or extracting text from a webpage.
    """
    try:
        from bs4 import BeautifulSoup

        from security.egress import safe_fetch

        status_code, _, body, final_url = safe_fetch(
            url, max_bytes=1_000_000, timeout=5
        )
        if status_code < 200 or status_code >= 300:
            return {
                "status": "error",
                "error": "The destination returned an unsuccessful response.",
            }
        html = body.decode("utf-8", errors="replace")

        soup = BeautifulSoup(html, "html.parser")

        # Remove scripts and styles
        for script in soup(["script", "style"]):
            script.decompose()

        text = soup.get_text(separator=" ", strip=True)
        # Limit to first 5000 chars to avoid context overflow
        return {
            "status": "success",
            "url": final_url.split("?", 1)[0],
            "content": text[:5000],
        }
    except ImportError:
        return {"status": "error", "error": "beautifulsoup4 package is missing."}
    except Exception:  # noqa: BLE001
        return {
            "status": "error",
            "error": "URL fetch denied or failed by outbound policy.",
        }


# List of all external tools to be imported by the coordinator
EXTERNAL_TOOLS = [web_search, calculate, get_current_datetime, fetch_url_content]
