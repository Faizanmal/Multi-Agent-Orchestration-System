import ast
import json
import logging
import operator
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import UTC, datetime
from typing import Any

logger = logging.getLogger(__name__)

_SAFE_BINOPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.Mod: operator.mod,
}
_SAFE_CMPOPS = {
    ast.Eq: operator.eq,
    ast.NotEq: operator.ne,
    ast.Lt: operator.lt,
    ast.LtE: operator.le,
    ast.Gt: operator.gt,
    ast.GtE: operator.ge,
    ast.In: lambda a, b: a in b,
    ast.NotIn: lambda a, b: a not in b,
}
_SAFE_UNARY = {ast.Not: operator.not_, ast.USub: operator.neg}


class WorkflowExecutionError(Exception):
    pass


class VisualWorkflowExecutor:
    """
    Executes a visual workflow defined by ReactFlow JSON (nodes and edges).
    Supports sequential and parallel fan-out, conditional branching, and
    cycle-safe dependency resolution.
    """

    def __init__(
        self,
        workflow_definition: dict[str, Any],
        context: dict[str, Any] | None = None,
        user=None,
        cancel_check=None,
        event_callback=None,
        resume_after_node: str | None = None,
    ):
        self.nodes: list[dict[str, Any]] = workflow_definition.get("nodes", [])
        self.edges: list[dict[str, Any]] = workflow_definition.get("edges", [])
        self.context = context or {}
        self.user = user
        self.cancel_check = cancel_check
        self.event_callback = event_callback
        self.resume_after_node = resume_after_node

        self.node_map = {node["id"]: node for node in self.nodes}
        self.outgoing_edges: dict[str, list] = {node["id"]: [] for node in self.nodes}
        self.incoming_edges: dict[str, list] = {node["id"]: [] for node in self.nodes}

        for edge in self.edges:
            src = edge.get("source")
            tgt = edge.get("target")
            if src and tgt:
                self.outgoing_edges.setdefault(src, []).append(edge)
                self.incoming_edges.setdefault(tgt, []).append(edge)

        self.execution_log: list[dict[str, Any]] = []
        self._max_parallel = int(
            (self.context.get("settings") or {}).get("max_parallel", 4)
        )

    def find_trigger_nodes(self) -> list[dict[str, Any]]:
        triggers = [
            n for n in self.nodes if n.get("data", {}).get("nodeType") == "trigger"
        ]
        if not triggers:
            triggers = [n for n in self.nodes if not self.incoming_edges.get(n["id"])]
        return triggers

    def execute(self) -> dict[str, Any]:
        triggers = self.find_trigger_nodes()
        if not triggers:
            raise WorkflowExecutionError(
                "No trigger nodes found in workflow definition."
            )

        logger.info(
            "Starting workflow execution. Found %s trigger nodes.", len(triggers)
        )

        completed_nodes: set[str] = (
            {key[5:] for key in self.context if key.startswith("node_")}
            if self.resume_after_node
            else set()
        )
        skipped_nodes: set[str] = (
            set(self.context.pop("_skipped_nodes", []))
            if self.resume_after_node
            else set()
        )
        ready = (
            {
                edge.get("target")
                for edge in self.outgoing_edges.get(self.resume_after_node, [])
            }
            if self.resume_after_node
            else {n["id"] for n in triggers}
        )
        if self.resume_after_node:
            completed_nodes.add(self.resume_after_node)
        visits_without_progress = 0
        max_stalls = max(len(self.nodes) * 3, 10)

        while ready:
            if self.cancel_check and self.cancel_check():
                return {
                    "status": "cancelled",
                    "context": self.context,
                    "log": self.execution_log,
                    "nodes_executed": len(completed_nodes),
                    "nodes_skipped": len(skipped_nodes),
                }
            batch_ids = [
                nid
                for nid in list(ready)
                if self._deps_satisfied(nid, completed_nodes, skipped_nodes)
            ]
            if not batch_ids:
                visits_without_progress += 1
                if visits_without_progress > max_stalls:
                    raise WorkflowExecutionError(
                        "Workflow appears cyclic or blocked by unmet dependencies."
                    )
                # Drop a stuck node that can never become ready
                stuck = next(iter(ready), None)
                if stuck:
                    ready.discard(stuck)
                    skipped_nodes.add(stuck)
                    self._append_log(
                        {
                            "node_id": stuck,
                            "status": "skipped",
                            "error": "Unmet dependencies or cycle",
                            "timestamp": datetime.now(UTC).isoformat(),
                        }
                    )
                continue

            visits_without_progress = 0
            batch_nodes = [
                self.node_map[nid] for nid in batch_ids if nid in self.node_map
            ]
            for nid in batch_ids:
                ready.discard(nid)

            batch_started = datetime.now(UTC).isoformat()
            results = self._execute_batch(batch_nodes)

            for node_id, outcome in results.items():
                if outcome.get("_failed"):
                    self._append_log(
                        {
                            "node_id": node_id,
                            "status": "failed",
                            "error": outcome.get("error"),
                            "started_at": batch_started,
                            "timestamp": datetime.now(UTC).isoformat(),
                        }
                    )
                    # Halt further scheduling for this branch
                    continue

                if outcome.get("status") == "awaiting_approval":
                    self._append_log(
                        {
                            "node_id": node_id,
                            "status": "awaiting_approval",
                            "result": outcome,
                            "started_at": batch_started,
                            "timestamp": datetime.now(UTC).isoformat(),
                        }
                    )
                    return {
                        "status": "awaiting_approval",
                        "paused_node_id": node_id,
                        "context": self.context,
                        "log": self.execution_log,
                        "nodes_executed": len(completed_nodes),
                        "nodes_skipped": len(skipped_nodes),
                        "skipped_nodes": list(skipped_nodes),
                    }

                self.context[f"node_{node_id}"] = outcome
                self._append_log(
                    {
                        "node_id": node_id,
                        "status": "success",
                        "result": outcome,
                        "started_at": batch_started,
                        "timestamp": datetime.now(UTC).isoformat(),
                    }
                )
                completed_nodes.add(node_id)

                current_node = self.node_map[node_id]
                for edge in self.outgoing_edges.get(node_id, []):
                    target_id = edge.get("target")
                    if (
                        not target_id
                        or target_id in completed_nodes
                        or target_id in skipped_nodes
                    ):
                        continue
                    if current_node.get("data", {}).get("nodeType") == "condition":
                        condition_met = bool(outcome.get("condition_met", False))
                        handle = str(edge.get("sourceHandle") or "").lower()
                        if (
                            handle in ("true", "false")
                            and handle != str(condition_met).lower()
                        ):
                            skipped_nodes.add(target_id)
                            continue
                    ready.add(target_id)

        status = (
            "completed"
            if len(completed_nodes) + len(skipped_nodes) >= len(self.nodes)
            else "partial"
        )
        return {
            "status": status,
            "context": self.context,
            "log": self.execution_log,
            "nodes_executed": len(completed_nodes),
            "nodes_skipped": len(skipped_nodes),
            "skipped_nodes": list(skipped_nodes),
        }

    def _append_log(self, event: dict[str, Any]) -> None:
        self.execution_log.append(event)
        if self.event_callback:
            try:
                self.event_callback(event)
            except Exception:
                logger.exception("Could not persist workflow step event")

    def _deps_satisfied(
        self, node_id: str, completed: set[str], skipped: set[str]
    ) -> bool:
        for edge in self.incoming_edges.get(node_id, []):
            src = edge.get("source")
            if src and src not in completed and src not in skipped:
                return False
        return True

    def _execute_batch(self, nodes: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
        if len(nodes) == 1:
            node = nodes[0]
            try:
                return {node["id"]: self._execute_node(node)}
            except Exception as e:  # noqa: BLE001
                logger.error("Error executing node %s: %s", node["id"], e)
                return {node["id"]: {"_failed": True, "error": str(e)}}

        results: dict[str, dict[str, Any]] = {}
        workers = min(self._max_parallel, len(nodes))
        with ThreadPoolExecutor(max_workers=workers) as pool:
            futures = {pool.submit(self._execute_node, n): n["id"] for n in nodes}
            for fut in as_completed(futures):
                node_id = futures[fut]
                try:
                    results[node_id] = fut.result()
                except Exception as e:  # noqa: BLE001
                    logger.error("Error executing node %s: %s", node_id, e)
                    results[node_id] = {"_failed": True, "error": str(e)}
        return results

    def _execute_node(self, node: dict[str, Any]) -> dict[str, Any]:
        data = node.get("data", {})
        node_type = data.get("nodeType", "action")
        logger.info("Executing node %s of type %s", node["id"], node_type)

        if self.context.get("execution_mode") == "replay" and node_type in (
            "agent",
            "action",
        ):
            from orchestration_contracts.models import ReplayJob
            from orchestration_contracts.replay_gateway import replay_agent_result

            job = ReplayJob.objects.get(pk=self.context["_replay_job_id"])
            return replay_agent_result(job, data, node["id"])

        if node_type == "trigger":
            return self._execute_trigger(data)
        if node_type in ("agent", "action"):
            return self._execute_agent(data)
        if node_type == "condition":
            return self._execute_condition(data)
        if node_type == "integration":
            return self._execute_integration(data, node_id=node["id"])
        raise WorkflowExecutionError(f"Unsupported workflow node type: {node_type}")

    def _execute_trigger(self, data: dict[str, Any]) -> dict[str, Any]:
        return {
            "event": "workflow_started",
            "timestamp": (
                self.context.get("_replay_clock")
                if self.context.get("execution_mode") == "replay"
                else datetime.now(UTC).isoformat()
            ),
            "payload": data.get("payload") or self.context.get("input_data", {}),
        }

    def _execute_agent(self, data: dict[str, Any]) -> dict[str, Any]:
        from .langchain_coordinator import execute_agent_task

        label = str(data.get("label", "")).lower()
        agent_type = data.get("agent_type") or data.get("agentType")
        if not agent_type:
            if data.get("nodeType") == "action" or "action" in label:
                agent_type = "action"
            elif "vision" in label:
                agent_type = "vision"
            elif "reasoning" in label:
                agent_type = "reasoning"
            elif "memory" in label:
                agent_type = "memory"
            else:
                agent_type = "orchestrator"

        task_desc = (
            data.get("description")
            or data.get("prompt")
            or "Analyse the provided context."
        )
        system_prompt = data.get("system_prompt") or data.get("systemPrompt")
        enabled_tools = data.get("enabled_tools") or data.get("enabledTools")
        context_payload = {
            **self.context,
            "system_prompt": system_prompt,
            "enabled_tools": enabled_tools,
        }
        context_str = json.dumps(context_payload, default=str)

        try:
            result = execute_agent_task.invoke(
                {
                    "agent_type": agent_type,
                    "task_description": task_desc,
                    "context_json": context_str,
                }
            )
            if isinstance(result, dict) and result.get("status") == "error":
                raise WorkflowExecutionError(
                    result.get("error") or f"Agent step '{agent_type}' failed."
                )
            return result
        except WorkflowExecutionError:
            raise
        except Exception as e:
            raise WorkflowExecutionError(
                f"Agent step '{agent_type}' failed: {e}"
            ) from e

    def _execute_condition(self, data: dict[str, Any]) -> dict[str, Any]:
        expression = (
            data.get("expression")
            or data.get("condition")
            or data.get("description")
            or ""
        )
        if not expression:
            raise WorkflowExecutionError("Condition nodes require an expression.")

        try:
            met = bool(self._eval_expression(str(expression), self.context))
            return {"condition_met": met, "expression": expression, "details": "ok"}
        except Exception as e:
            raise WorkflowExecutionError(
                f"Condition expression '{expression}' failed: {e}"
            ) from e

    def _eval_expression(self, expr: str, ctx: dict[str, Any]) -> Any:
        """Safe-ish eval for simple boolean/comparison expressions over context."""
        # Allow dotted lookups like node_abc.result.status via a flat namespace
        flat: dict[str, Any] = {"context": ctx, "input_data": ctx.get("input_data", {})}
        for key, value in ctx.items():
            flat[key] = value
            if isinstance(value, dict):
                for k2, v2 in value.items():
                    flat[f"{key}_{k2}"] = v2

        tree = ast.parse(expr, mode="eval")

        def _eval(node: ast.AST) -> Any:
            if isinstance(node, ast.Expression):
                return _eval(node.body)
            if isinstance(node, ast.Constant):
                return node.value
            if isinstance(node, ast.Name):
                if node.id in flat:
                    return flat[node.id]
                raise NameError(node.id)
            if isinstance(node, ast.UnaryOp) and type(node.op) in _SAFE_UNARY:
                return _SAFE_UNARY[type(node.op)](_eval(node.operand))
            if isinstance(node, ast.BinOp) and type(node.op) in _SAFE_BINOPS:
                return _SAFE_BINOPS[type(node.op)](_eval(node.left), _eval(node.right))
            if isinstance(node, ast.BoolOp):
                values = [_eval(v) for v in node.values]
                if isinstance(node.op, ast.And):
                    return all(values)
                if isinstance(node.op, ast.Or):
                    return any(values)
            if isinstance(node, ast.Compare):
                left = _eval(node.left)
                for op, comparator in zip(node.ops, node.comparators, strict=False):
                    right = _eval(comparator)
                    fn = _SAFE_CMPOPS.get(type(op))
                    if not fn or not fn(left, right):
                        return False
                    left = right
                return True
            if isinstance(node, ast.Subscript):
                value = _eval(node.value)
                key = _eval(node.slice)
                return value[key]
            if isinstance(node, ast.Attribute):
                value = _eval(node.value)
                return (
                    getattr(value, node.attr)
                    if not isinstance(value, dict)
                    else value[node.attr]
                )
            raise ValueError(f"Unsupported expression: {ast.dump(node)}")

        return _eval(tree)

    def _execute_integration(
        self, data: dict[str, Any], node_id: str = ""
    ) -> dict[str, Any]:
        if self.context.get("_preview_mode"):
            raise WorkflowExecutionError(
                "Integration calls are disabled in preview mode."
            )
        tool_name = data.get("tool_name")
        params = data.get("params", {})
        if not isinstance(params, dict):
            raise WorkflowExecutionError(
                "Integration tool parameters must be a JSON object."
            )

        if self.context.get("execution_mode") == "replay":
            from orchestration_contracts.models import ReplayJob
            from orchestration_contracts.provenance import scrub
            from orchestration_contracts.replay_gateway import replay_tool_result

            job = ReplayJob.objects.get(pk=self.context["_replay_job_id"])
            if data.get("tool_name") == "calculate":
                from . import external_tools

                return external_tools.calculate.invoke(params)
            result = replay_tool_result(
                job, str(data.get("tool_name") or ""), scrub(params), node_id
            )
            if result.get("status") != "success":
                raise WorkflowExecutionError(
                    result.get("message", "Replay dependency unavailable.")
                )
            return result

        builtin_tools = {
            "web_search",
            "calculate",
            "fetch_url_content",
            "get_current_datetime",
        }
        if tool_name in builtin_tools:
            try:
                from . import external_tools

                result = getattr(external_tools, tool_name).invoke(params)
                if isinstance(result, dict) and (
                    result.get("status") == "error" or result.get("error")
                ):
                    raise WorkflowExecutionError(
                        result.get("error") or f"Built-in tool '{tool_name}' failed."
                    )
                return result
            except Exception as e:
                raise WorkflowExecutionError(
                    f"Built-in tool '{tool_name}' failed: {e}"
                ) from e

        if not self.user or not getattr(self.user, "is_authenticated", False):
            raise WorkflowExecutionError(
                "Connect an account before running this integration tool."
            )

        from api_integrations.registry import IntegrationToolRegistry

        result = IntegrationToolRegistry.execute(
            tool_name,
            params,
            user=self.user,
            run_id=self.context.get("run_id"),
            node_id=node_id,
        )
        if result.get("status") == "awaiting_approval":
            return result
        if result.get("status") != "success":
            raise WorkflowExecutionError(
                result.get("message") or f"Integration tool '{tool_name}' failed."
            )
        return result
