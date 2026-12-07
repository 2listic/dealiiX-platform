"""Translate native argument conventions at the service boundary."""

from file_ports import LEGACY_FILE_INPUT, ordered_file_inputs


def named_ports(definition, side):
    ports = {}
    for index in definition[side]:
        argument = (
            {"name": "self", "type": definition.get("output_type", definition["type"])}
            if index == -1 else definition["arguments"][index]
        )
        port_id = argument.get("port_id") or argument["name"] or f"arg-{index}"
        if port_id in ports:
            raise ValueError(f"{definition['type']}: duplicate {side} ID {port_id!r}")
        port = {field: argument[field] for field in
                ("name", "type", "max_connections", "min_connections", "choices", "configuration_path", "bases", "runtime_value", "runtime_input")
                if field in argument}
        port["name"] = port["name"] or port_id
        if index == -1 and "output_type" not in definition and definition.get("bases"):
            port["bases"] = definition["bases"]
        if "base" in argument:
            port["bases"] = list(dict.fromkeys([*port.get("bases", []), argument["base"]]))
        if side == "outputs" and index in definition["inputs"] and argument.get("connection_type") == "pass_through":
            port["passthrough_input"] = port_id
        ports[port_id] = port
    return ports


def public_registry(registry):
    result = {}
    for key, node in registry.items():
        if key.startswith("__"):
            result[key] = node
            continue
        entry = {k: v for k, v in node.items() if k not in {"arguments", "_file_inputs"}}
        definition = ordered_file_inputs(node, node["_file_inputs"]) if node.get("_file_inputs") else node
        if node.get("_file_inputs"):
            entry["file_inputs"] = node["_file_inputs"]
        for side in ("inputs", "outputs"):
            entry[side] = named_ports(definition, side)
        if LEGACY_FILE_INPUT in entry["inputs"]:
            entry["inputs"][LEGACY_FILE_INPUT]["name"] = "Input file"
        if isinstance(node.get("value"), dict) and "registry" in node["value"]:
            entry["value"] = {"registry": public_registry(node["value"]["registry"])}
        if node.get("selection_source"):
            entry.pop("configuration", None)
            entry.pop("configuration_exposable", None)
            for port in entry["outputs"].values():
                port.pop("configuration_path", None)
        result[key] = entry
    return result
