"""Ordered native interfaces for file arguments on orchestrated stages."""

import re

FILE_PORT = "orchestrator::file"
LEGACY_FILE_INPUT = "Input files"
FILE_INPUT_ID = "input-file-"
REFERENCE = re.compile(r"\{(?:(input|input_dir|output):([^{}]+)|(workdir|rundir|workflowdir))\}")


def input_paths(arguments):
    """Keep the first occurrence of each file in command-line order."""
    return list(dict.fromkeys(
        match[2] for argument in arguments or () for match in REFERENCE.finditer(argument)
        if match[1] in {"input", "input_dir"}
    ))


def ordered_file_inputs(definition, paths):
    """Replace the legacy aggregate input with one native input per file."""
    return instance_file_ports(definition, "inputs", paths)


def instance_file_outputs(definition, paths):
    return instance_file_ports(definition, "outputs", paths)


def instance_file_declarations(side, entries):
    """Fixed paths and named ports whose paths come from a connected File."""
    direction = side[:-1]
    result = {}
    for order, entry in enumerate(entries, start=1):
        port_id = f"{direction}-file-{order}"
        result[port_id] = (
            {"type": FILE_PORT, "alias": entry["id"]}
            if isinstance(entry, dict)
            else {"type": FILE_PORT, "path": entry}
        )
    return result


def instance_file_ports(definition, side, paths):
    arguments = list(definition["arguments"])
    indices = [
        index for index in definition[side]
        if index < 0 or arguments[index]["type"] != FILE_PORT or (
            side == "inputs" and "parameter_file" in definition and
            arguments[index].get("port_id") == definition["parameter_file"]["template_port"]
        )
    ]
    direction = side[:-1]
    for order, (port_id, entry) in enumerate(instance_file_declarations(side, paths).items(), 1):
        name = entry.get("alias", entry.get("path"))
        indices.append(len(arguments))
        arguments.append({
            "name": f"{direction.capitalize()} file {order} · {name}",
            "type": FILE_PORT,
            "port_id": port_id,
            "connection_type": direction,
            **({"max_connections": 1} if side == "inputs" else {}),
        })
    return {**definition, "arguments": arguments, side: indices}
