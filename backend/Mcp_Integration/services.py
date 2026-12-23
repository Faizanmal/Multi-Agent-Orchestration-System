# MCP Integration Services

import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Any


class MCPToolRegistry:
    """Registry for managing available MCP tools."""

    ENABLED_OPERATIONS = frozenset({"calculator", "web_search"})

    def __init__(self):
        self.tools = {
            "file_system": {
                "name": "file_system",
                "description": "File system operations (read, write, list)",
                "category": "system",
                "parameters_schema": {
                    "operation": {
                        "type": "string",
                        "enum": ["read", "write", "list", "delete"],
                    },
                    "path": {"type": "string"},
                    "content": {"type": "string", "required": False},
                },
                "capabilities": ["file_read", "file_write", "directory_list"],
            },
            "web_search": {
                "name": "web_search",
                "description": "Search the web for information",
                "category": "search",
                "parameters_schema": {
                    "query": {"type": "string"},
                    "max_results": {"type": "integer", "default": 5},
                },
                "capabilities": ["web_search", "information_retrieval"],
            },
            "calculator": {
                "name": "calculator",
                "description": "Perform mathematical calculations",
                "category": "computation",
                "parameters_schema": {
                    "expression": {"type": "string"},
                    "precision": {"type": "integer", "default": 6},
                },
                "capabilities": ["math_calculation", "numerical_computation"],
            },
            "database": {
                "name": "database",
                "description": "Database operations (query, insert, update)",
                "category": "data",
                "parameters_schema": {
                    "operation": {
                        "type": "string",
                        "enum": ["query", "insert", "update", "delete"],
                    },
                    "table": {"type": "string"},
                    "data": {"type": "object", "required": False},
                    "where": {"type": "object", "required": False},
                },
                "capabilities": ["database_query", "data_management"],
            },
            "email": {
                "name": "email",
                "description": "Send and manage emails",
                "category": "communication",
                "parameters_schema": {
                    "operation": {"type": "string", "enum": ["send", "read", "list"]},
                    "to": {"type": "string", "required": False},
                    "subject": {"type": "string", "required": False},
                    "body": {"type": "string", "required": False},
                },
                "capabilities": ["email_send", "email_management"],
            },
            "calendar": {
                "name": "calendar",
                "description": "Calendar and scheduling operations",
                "category": "productivity",
                "parameters_schema": {
                    "operation": {
                        "type": "string",
                        "enum": ["create_event", "list_events", "update_event"],
                    },
                    "title": {"type": "string", "required": False},
                    "start_time": {"type": "string", "required": False},
                    "end_time": {"type": "string", "required": False},
                },
                "capabilities": ["calendar_management", "event_scheduling"],
            },
        }

    def get_available_tools(self) -> list[dict]:
        """Get list of all available tools."""
        return [self.tools[name] for name in sorted(self.ENABLED_OPERATIONS)]

    def get_tool(self, tool_name: str) -> dict | None:
        """Get specific tool by name."""
        if tool_name not in self.ENABLED_OPERATIONS:
            return None
        return self.tools.get(tool_name)

    def get_tools_by_category(self, category: str) -> list[dict]:
        """Get tools filtered by category."""
        return [tool for tool in self.tools.values() if tool["category"] == category]

    def get_tools_by_capability(self, capability: str) -> list[dict]:
        """Get tools that have a specific capability."""
        return [
            tool for tool in self.tools.values() if capability in tool["capabilities"]
        ]


class MCPService:
    """Core service for MCP tool execution and management."""

    def __init__(self):
        self.registry = MCPToolRegistry()
        self.executor = ThreadPoolExecutor(max_workers=5)

    def execute_tool(
        self, tool_name: str, parameters: dict, session_id: str | None = None
    ) -> dict:
        """Execute a single MCP tool."""
        start_time = time.time()

        try:
            # This hard-coded server allowlist is authoritative; descriptions,
            # manifests, session context and agent prompts cannot grant execution.
            if tool_name not in {"calculator", "web_search"}:
                return {
                    "success": False,
                    "error": "Tool operation is not enabled by server policy.",
                    "execution_time": time.time() - start_time,
                }
            tool_config = self.registry.get_tool(tool_name)
            if not tool_config:
                return {
                    "success": False,
                    "error": "Tool is not available.",
                    "execution_time": time.time() - start_time,
                }

            # Validate parameters (basic validation)
            if not self._validate_parameters(
                parameters, tool_config["parameters_schema"]
            ):
                return {
                    "success": False,
                    "error": "Invalid parameters",
                    "execution_time": time.time() - start_time,
                }

            # Execute tool based on type
            result = self._execute_tool_implementation(tool_name, parameters)
            import json

            if (
                len(json.dumps(result, ensure_ascii=False, default=str).encode("utf-8"))
                > 256_000
            ):
                return {
                    "success": False,
                    "error": "Tool output exceeded the response limit.",
                    "execution_time": time.time() - start_time,
                    "tool_name": tool_name,
                }

            execution_time = time.time() - start_time

            return {
                "success": True,
                "result": result,
                "execution_time": execution_time,
                "tool_name": tool_name,
                "session_id": session_id,
            }

        except Exception:  # noqa: BLE001
            return {
                "success": False,
                "error": "Tool execution failed.",
                "execution_time": time.time() - start_time,
                "tool_name": tool_name,
                "session_id": session_id,
            }

    def execute_tools_sequential(
        self, tools_config: list[dict], session_id: str | None = None
    ) -> list[dict]:
        """Execute multiple tools sequentially."""
        if not isinstance(tools_config, list) or len(tools_config) > 10:
            return [
                {"success": False, "error": "Tool batch exceeds the request limit."}
            ]
        results = []

        for tool_config in tools_config:
            tool_name = tool_config.get("tool_name")
            parameters = tool_config.get("parameters", {})

            result = self.execute_tool(tool_name, parameters, session_id)
            results.append(result)

            # Stop execution if a critical tool fails
            if not result["success"] and tool_config.get("critical", False):
                break

        return results

    def execute_tools_parallel(
        self, tools_config: list[dict], session_id: str | None = None
    ) -> list[dict]:
        """Execute multiple tools in parallel."""
        if not isinstance(tools_config, list) or len(tools_config) > 5:
            return [
                {"success": False, "error": "Tool batch exceeds the request limit."}
            ]
        futures = []

        for tool_config in tools_config:
            tool_name = tool_config.get("tool_name")
            parameters = tool_config.get("parameters", {})

            future = self.executor.submit(
                self.execute_tool, tool_name, parameters, session_id
            )
            futures.append(future)

        results = []
        for future in as_completed(futures):
            try:
                result = future.result()
                results.append(result)
            except Exception:  # noqa: BLE001
                results.append(
                    {
                        "success": False,
                        "error": "Tool execution failed.",
                        "execution_time": 0,
                    }
                )

        return results

    def recommend_tools_for_task(
        self, task_description: str, task_type: str, agent_capabilities: list[str]
    ) -> list[dict]:
        """Recommend tools based on task description and type."""
        recommendations = []

        # Simple keyword-based recommendation (could be enhanced with ML)
        task_lower = task_description.lower()

        for tool in self.registry.get_available_tools():
            score = 0

            # Check category match
            if task_type.lower() in tool["category"].lower():
                score += 0.5

            # Check capability keywords
            for capability in tool["capabilities"]:
                if any(keyword in task_lower for keyword in capability.split("_")):
                    score += 0.3

            # Check description keywords
            if any(
                keyword in task_lower for keyword in tool["description"].lower().split()
            ):
                score += 0.2

            if score > 0:
                recommendations.append(
                    {
                        "tool": tool,
                        "score": score,
                        "reason": f"Matches {task_type} tasks with relevant capabilities",
                    }
                )

        # Sort by score descending
        recommendations.sort(key=lambda x: x["score"], reverse=True)

        return recommendations[:5]  # Return top 5 recommendations

    def execute_tool_with_context(
        self, tool_name: str, parameters: dict, context: dict
    ) -> dict:
        """Context is data, never authority or an executable tool argument."""
        del context
        return self.execute_tool(tool_name, parameters)

    def _validate_parameters(self, parameters: dict, schema: dict) -> bool:
        """Validate exact argument names, primitive types, bounds and enums."""
        if not isinstance(parameters, dict) or len(parameters) > 8:
            return False
        import json

        try:
            if len(json.dumps(parameters, ensure_ascii=False).encode("utf-8")) > 64_000:
                return False
        except (TypeError, ValueError):
            return False
        if set(parameters) - set(schema):
            return False
        for param_name, param_config in schema.items():
            if (
                param_config.get("required", "default" not in param_config)
                and param_name not in parameters
            ):
                return False
            if param_name not in parameters:
                continue
            value = parameters[param_name]
            expected = param_config.get("type")
            if expected == "string" and (
                not isinstance(value, str) or len(value) > 2000
            ):
                return False
            if expected == "integer" and (
                not isinstance(value, int) or isinstance(value, bool)
            ):
                return False
            if expected == "object" and not isinstance(value, dict):
                return False
            if "enum" in param_config and value not in param_config["enum"]:
                return False
        if "precision" in parameters and not 0 <= parameters["precision"] <= 12:
            return False
        return not (
            "max_results" in parameters and not 1 <= parameters["max_results"] <= 5
        )

    def _execute_tool_implementation(self, tool_name: str, parameters: dict) -> Any:
        """Execute the actual tool implementation."""

        if tool_name == "calculator":
            expression = parameters.get("expression", "")
            precision = parameters.get("precision", 6)

            try:
                if len(expression) > 512 or "**" in expression:
                    return {"error": "Calculation exceeds arithmetic limits."}
                import ast
                import operator

                def safe_eval(expr):
                    ops = {
                        ast.Add: operator.add,
                        ast.Sub: operator.sub,
                        ast.Mult: operator.mul,
                        ast.Div: operator.truediv,
                        ast.USub: operator.neg,
                    }

                    def _eval(node):
                        if isinstance(node, ast.Constant) and isinstance(
                            node.value, (int, float)
                        ):
                            return node.value
                        elif isinstance(node, ast.Num):
                            return node.n  # For older python versions
                        elif isinstance(node, ast.BinOp):
                            return ops[type(node.op)](
                                _eval(node.left), _eval(node.right)
                            )
                        elif isinstance(node, ast.UnaryOp):
                            return ops[type(node.op)](_eval(node.operand))
                        raise TypeError("Unsupported node")

                    return _eval(ast.parse(expr, mode="eval").body)

                result = safe_eval(expression)
                return {
                    "result": round(float(result), precision),
                    "expression": expression,
                }
            except Exception as e:  # noqa: BLE001
                return {"error": f"Calculation error: {e!s}"}

        elif tool_name == "file_system":
            return {
                "error": "File system tools are disabled until a sandboxed executor is configured."
            }

        elif tool_name == "web_search":
            query = parameters.get("query", "")
            try:
                import json
                import urllib.parse

                from security.egress import safe_fetch

                url = f"https://en.wikipedia.org/w/api.php?action=query&list=search&srsearch={urllib.parse.quote(query)}&utf8=&format=json"
                status_code, _, body, _ = safe_fetch(
                    url, allowlist={"en.wikipedia.org"}, max_bytes=256_000, timeout=5
                )
                if status_code != 200:
                    return {
                        "error": "Search provider returned an unsuccessful response."
                    }
                data = json.loads(body)

                results = []
                for item in data.get("query", {}).get("search", [])[
                    : parameters.get("max_results", 5)
                ]:
                    # Clean simple HTML tags from snippets
                    import re

                    clean_snippet = re.sub(r"<[^>]+>", "", item.get("snippet", ""))
                    results.append(
                        {"title": item.get("title"), "snippet": clean_snippet}
                    )

                return {"query": query, "results": results}
            except Exception:  # noqa: BLE001
                return {"error": "Search denied or failed by outbound policy."}

        elif tool_name == "database":
            return {
                "error": "Database MCP tool requires connection string and credentials configuration. Use Supabase integration instead if available."
            }

        elif tool_name == "email":
            return {
                "error": "Email MCP tool requires active Gmail or Outlook integration. Please use 'gmail.send' native tool instead."
            }

        elif tool_name == "calendar":
            return {
                "error": "Calendar MCP tool requires active Google Calendar or Outlook integration. Please use native tools."
            }

        else:
            return {
                "message": f"Tool {tool_name} executed with parameters",
                "parameters": parameters,
            }
