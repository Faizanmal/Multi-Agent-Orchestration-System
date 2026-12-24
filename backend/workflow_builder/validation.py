"""Validation for the subset of nodes implemented by VisualWorkflowExecutor."""

SUPPORTED = {"trigger", "agent", "action", "condition", "integration"}
JSON_SCHEMA_TYPES = {
    "object",
    "array",
    "string",
    "number",
    "integer",
    "boolean",
    "null",
}


def _check_schema_shape(schema):
    if not isinstance(schema, dict):
        raise ValueError("schema must be an object")
    kind = schema.get("type")
    if (
        kind is not None
        and kind not in JSON_SCHEMA_TYPES
        and not (
            isinstance(kind, list) and all(item in JSON_SCHEMA_TYPES for item in kind)
        )
    ):
        raise ValueError(f"unsupported schema type {kind!r}")
    if "required" in schema and (
        not isinstance(schema["required"], list)
        or not all(isinstance(item, str) for item in schema["required"])
    ):
        raise ValueError("required must be an array of strings")
    if "properties" in schema:
        if not isinstance(schema["properties"], dict):
            raise ValueError("properties must be an object")
        for child in schema["properties"].values():
            _check_schema_shape(child)
    if "items" in schema:
        _check_schema_shape(schema["items"])


def validate_definition(nodes, edges, user=None, settings=None):
    errors = []
    if not isinstance(nodes, list) or not nodes:
        return ["Workflow must contain at least one node."]
    by_id = {}
    for i, node in enumerate(nodes):
        if not isinstance(node, dict) or not node.get("id"):
            errors.append(f"nodes[{i}] requires a stable id.")
            continue
        if node["id"] in by_id:
            errors.append(f"Duplicate node id: {node['id']}.")
        by_id[node["id"]] = node
        data = node.get("data") or {}
        if not isinstance(data, dict):
            errors.append(f"Node {node['id']} data must be an object.")
            data = {}
        kind = data.get("nodeType") or node.get("type")
        if kind not in SUPPORTED:
            errors.append(f"Node {node['id']} uses unsupported type '{kind}'.")
        for port_key in ("inputs", "outputs"):
            if port_key in data and (
                not isinstance(data[port_key], list)
                or not all(isinstance(port, str) for port in data[port_key])
            ):
                errors.append(
                    f"Node {node['id']} {port_key} must be a list of port names."
                )
        for schema_key in ("input_schema", "output_schema"):
            schema = data.get(schema_key)
            if schema is not None:
                if not isinstance(schema, dict):
                    errors.append(
                        f"Node {node['id']} {schema_key} must be a JSON Schema object."
                    )
                else:
                    try:
                        from jsonschema import Draft202012Validator

                        Draft202012Validator.check_schema(schema)
                    except ImportError:
                        try:
                            _check_schema_shape(schema)
                        except ValueError as exc:
                            errors.append(
                                f"Node {node['id']} has invalid {schema_key}: {exc}."
                            )
                    except Exception as exc:  # noqa: BLE001
                        errors.append(
                            f"Node {node['id']} has invalid {schema_key}: {exc}."
                        )
        if kind == "condition" and not (
            data.get("expression") or data.get("condition") or data.get("description")
        ):
            errors.append(f"Condition node {node['id']} requires an expression.")
        elif kind == "integration":
            tool = data.get("tool_name")
            if not tool:
                errors.append(f"Integration node {node['id']} requires tool_name.")
            elif (
                tool
                not in {
                    "web_search",
                    "calculate",
                    "fetch_url_content",
                    "get_current_datetime",
                }
                and not user
            ):
                errors.append(
                    f"Integration node {node['id']} requires an authenticated user."
                )
            elif (
                tool
                and tool
                not in {
                    "web_search",
                    "calculate",
                    "fetch_url_content",
                    "get_current_datetime",
                }
                and user
            ):
                try:
                    from api_integrations.registry import IntegrationToolRegistry

                    allowed = {
                        item.get("name")
                        for item in IntegrationToolRegistry.all_tool_definitions(user)
                    }
                    if tool not in allowed:
                        errors.append(
                            f"Integration node {node['id']} uses unauthorized or unavailable tool '{tool}'."
                        )
                except Exception:  # noqa: BLE001
                    errors.append(
                        f"Integration node {node['id']} tool permissions could not be verified."
                    )
            if data.get("requires_credential") and not data.get("connection_ref"):
                errors.append(
                    f"Integration node {node['id']} is missing a credential connection reference."
                )
    if not any(
        (n.get("data") or {}).get("nodeType") == "trigger" or n.get("type") == "trigger"
        for n in nodes
        if isinstance(n, dict)
    ):
        errors.append("Workflow requires a trigger node.")
    adjacency = {key: [] for key in by_id}
    incoming = {key: 0 for key in by_id}
    outgoing = {key: 0 for key in by_id}
    for i, edge in enumerate(edges if isinstance(edges, list) else []):
        if not isinstance(edge, dict):
            errors.append(f"Edge {i} must be an object.")
            continue
        src, dst = edge.get("source"), edge.get("target")
        if src not in by_id or dst not in by_id:
            errors.append(f"Edge {i} references a missing node.")
            continue
        adjacency[src].append(dst)
        incoming[dst] += 1
        outgoing[src] += 1
        src_data = by_id[src].get("data") or {}
        dst_data = by_id[dst].get("data") or {}
        source_handle, target_handle = edge.get("sourceHandle"), edge.get(
            "targetHandle"
        )
        if (
            isinstance(src_data, dict)
            and source_handle
            and src_data.get("outputs")
            and source_handle not in src_data["outputs"]
        ):
            errors.append(
                f"Edge {i} references missing output '{source_handle}' on node {src}."
            )
        if (
            isinstance(dst_data, dict)
            and target_handle
            and dst_data.get("inputs")
            and target_handle not in dst_data["inputs"]
        ):
            errors.append(
                f"Edge {i} references missing input '{target_handle}' on node {dst}."
            )
    visiting, visited = set(), set()

    def visit(node_id):
        if node_id in visiting:
            return True
        if node_id in visited:
            return False
        visiting.add(node_id)
        cyclic = any(visit(child) for child in adjacency[node_id])
        visiting.remove(node_id)
        visited.add(node_id)
        return cyclic

    if any(visit(key) for key in adjacency):
        errors.append("Workflow contains a cycle unsupported by the executor.")
    # Every non-trigger node needs an incoming connection; terminal nodes need no outgoing edge.
    for key, node in by_id.items():
        if (
            not incoming[key]
            and (node.get("data") or {}).get("nodeType", node.get("type")) != "trigger"
        ):
            errors.append(f"Node {key} has no incoming connection.")
    for key, node in by_id.items():
        data = node.get("data") or {}
        if (
            isinstance(data, dict)
            and data.get("outputs")
            and outgoing[key] == 0
            and not data.get("terminal", False)
        ):
            errors.append(f"Node {key} declares outputs but has no connected output.")
    settings = settings or {}
    budget = settings.get("cost_budget")
    if budget is not None:
        try:
            cost = sum(
                float((n.get("data") or {}).get("estimated_cost", 0))
                for n in nodes
                if isinstance(n, dict)
            )
            if cost > float(budget):
                errors.append("Estimated workflow cost exceeds the configured budget.")
        except (TypeError, ValueError):
            errors.append("Cost budget and estimates must be numeric.")
    return errors
