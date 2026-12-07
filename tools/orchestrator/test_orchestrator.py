"""Exercise the CLI using real local executables and isolated run directories."""

import json
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from urllib.parse import quote

from protocol import Error, FileBinding, Stage, configuration, describe, leaf, plan, read, write

CLI = Path(__file__).with_name("orchestrator")


def stage(name, **fields):
    return {"type": f"orchestrator::{name}", "node_type": "void_function", **fields}


def linkage(source, target):
    return {"source": source, "target": target, "source_output": 0, "target_input": 0}


def file_node(
    path,
    *,
    input_file=False,
    output_file=False,
    optional=False,
    location="workdir",
    kind="GenericFile",
    target="auto",
):
    return stage(
        kind,
        configuration={
            key: leaf(value, "[Anything]", "")
            for key, value in {
                "path": path,
                "input_file": str(input_file).lower(),
                "output_file": str(output_file).lower(),
                "optional": str(optional).lower(),
                "location": location,
                **({"target": target} if kind != "GenericFile" else {}),
            }.items()
        },
    )


def file_edge(source, target, *, produced):
    return {
        **linkage(source, target),
        "source_output": 1 if produced else 0,
        "target_input": 0 if produced else 1,
    }


class OrchestratorTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix="orchestrator-tests-")
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.runs = self.root / "records"
        self.jobs = self.root / "execution"
        self.config = self.root / "backend.config.json"
        self.network = self.root / "network.json"
        self.write_target("Success", 'cp "$1" copied.json\n', "parameters.json")
        self.write_target("Failure", "exit 3\n")
        self.write_target("Slow", "sleep 30\n")

    def write_target(self, name, script, filename="", argv=None):
        program = self.root / name
        program.write_text("#!/bin/sh\n" + script)
        program.chmod(0o700)
        data = (
            read(self.config)
            if self.config.exists()
            else {
                "runs_directory": leaf(str(self.runs), "[DirectoryName]", ""),
                "Hosts": {"local": self.host(self.jobs)},
                "Executables": {},
            }
        )
        data["Executables"][name] = {
            "target": leaf("local", "[Anything]", ""),
            "node_id": leaf(name, "[Anything]", ""),
            "binary": leaf(str(program), "[FileName]", ""),
            "parameter_file": leaf(filename, "[Anything]", ""),
            "legacy_file_ports": leaf("true", "[Bool]", ""),
        }
        if argv is not None:
            data["Executables"][name]["argv"] = {
                index: leaf(argument, "[Anything]", "")
                for index, argument in argv.items()
            }
        write(self.config, data)

    def host(self, directory):
        return {key: leaf(str(directory), "[DirectoryName]", "") for key in ("workdir", "rundir")}

    def write_graph(self, nodes, edges):
        write(
            self.network,
            {
                "backend": {"id": "orchestrator"},
                "workflow": {"nodes": nodes, "edges": edges},
            },
        )

    def test_coral_elementary_values_accept_defaults_and_native_connections(self):
        from parameter_files import lower_coral_values

        kind = "std::vector<double>"
        declaration = {"path": ["value"], "type": kind, "input": True, "output": False}
        nodes = {
            "0": {"type": kind, "qualified_id": "0", "value": "[1.0]"},
            "1": {"type": kind, "qualified_id": "1", "value": "[]",
                  "configuration": {"value": leaf("[2.0]", "[Anything]", "")},
                  "configuration_exposures": {"exposures": [declaration]}},
            "2": {"type": kind, "qualified_id": "2", "value": "[]",
                  "configuration": {"value": leaf("[3.0]", "[Anything]", "")}},
            "3": {"type": "Consumer", "qualified_id": "3"},
        }
        edges = {
            "0": {"source": 0, "source_output": 0, "target": 1,
                  "target_handle": "parameter-input-%5B%22value%22%5D"},
            "1": {"source": 1, "source_output": 0, "target": 3, "target_input": 0},
        }
        lower_coral_values({"nodes": nodes, "edges": edges},
                           {kind: {"node_type": "elementary_constructor"}}, {})
        self.assertEqual(nodes["2"]["value"], "[3.0]")
        self.assertNotIn("configuration_exposures", nodes["1"])
        self.assertEqual(edges, {"1": {"source": 0, "source_output": 0,
                                       "target": 3, "target_input": 0}})

    def test_native_preflight_rejects_bad_edges_inside_nested_coral_graphs(self):
        from protocol import identify, native_graph

        def definition(kind, direction, **fields):
            return {
                "type": kind, "node_type": "void_function", **fields,
                "arguments": [
                    {"name": "value", "type": kind, "connection_type": direction}
                ],
                "inputs": [0] if direction == "input" else [],
                "outputs": [0] if direction == "output" else [],
            }

        registry = {"string": definition("string", "output"), "int": definition("int", "input")}
        child = {
            "nodes": {"0": {"type": "string"}, "1": {"type": "int"}, "2": {"type": "string"}},
            "edges": {"0": linkage(0, 1)},
        }
        network = {"workflow": {"nodes": {
            "0": {"type": "coral::Network", "node_type": "network", "value": {"workflow": child}},
        }, "edges": {}}}
        identify(network, "", set())
        with self.assertRaisesRegex(Error, "string is incompatible with int") as incompatible:
            native_graph(network, registry)
        self.assertEqual(incompatible.exception.qualified_id, "0_1")
        registry["int"]["arguments"][0]["type"] = "string"
        native_graph(network, registry)
        child["edges"]["1"] = linkage(2, 1)
        with self.assertRaisesRegex(Error, "target port accepts at most 1"):
            native_graph(network, registry)
        child["edges"] = {"0": linkage(1, 0)}
        with self.assertRaisesRegex(Error, "unknown source port"):
            native_graph(network, registry)

    def test_native_selection_edges_check_the_offered_domain(self):
        from protocol import identify, native_graph

        def definition(kind, direction, choices):
            return {"type": kind, "node_type": "void_function",
                    "arguments": [{"name": "method", "type": "selection", "choices": choices,
                                   "connection_type": direction}],
                    "inputs": [0] if direction == "input" else [],
                    "outputs": [0] if direction == "output" else []}

        registry = {"producer": definition("producer", "output", ["CG"]),
                    "consumer": definition("consumer", "input", ["GMRES", "CG"])}
        graph = {"workflow": {"nodes": {"0": {"type": "producer"}, "1": {"type": "consumer"}},
                              "edges": {"0": linkage(0, 1)}}}
        identify(graph, "", set())
        native_graph(graph, registry)
        registry["producer"]["arguments"][0]["choices"].append("LU")
        with self.assertRaisesRegex(Error, "selection.*incompatible"):
            native_graph(graph, registry)

    def test_immersx_target_publishes_concrete_family_metadata(self):
        tree = read(self.config)
        tree["Executables"]["ImmersXLocal"] = {
            key: leaf(value, "[Anything]", "")
            for key, value in {
                "binary": "/opt/coral/bin/coral", "plugin": "/opt/immersx/plugin.so",
                "plugin_id": "immersx", "target": "local",
                "legacy_file_ports": "true",
                "node_id": "immersx::coral", "display_name": "ImmersX CORAL",
                "class_name": "ImmersX", "overload_group": "ImmersX CORAL", "variant_name": "Local",
                "palette_subsection": "Local",
            }.items()
        }
        config = configuration(tree)
        child = {"__backend": {"id": "coral", "plugin": "immersx"}}
        key = "orchestrator::immersx::coral"
        discovery = {name: child if name == key else {} for name in config.targets}
        node = describe(config, discovery)[key]
        self.assertEqual((node["class_name"], node["overload_group"], node["variant_name"]),
                         ("ImmersX", "ImmersX CORAL", "Local"))
        self.assertEqual(node["value"]["registry"], child)
        self.assertTrue(node["configuration_exposable"])
        self.assertNotIn("palette_section", node)
        self.assertEqual(node["palette_subsection"], "Local")


if __name__ == "__main__":
    unittest.main()
