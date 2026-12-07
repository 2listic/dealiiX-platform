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

from execution import (
    Machine, SlurmHold, materialize, slurm_input_failure, stage_argv, stream_copy,
    submit_slurm, sync_slurm_hold,
)
from file_artifacts import resolve_references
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

    def test_coral_application_owns_mpi_launch(self):
        tree = read(self.config)
        tree["Hosts"]["local"]["mpi"] = {
            "coral_mode": leaf("application", "[Anything]", ""),
            "launcher": leaf("/bin/echo", "[Anything]", ""),
        }
        tree["Executables"]["Coupling"] = {
            name: leaf(value, "[Anything]", "")
            for name, value in {
                "binary": "/opt/coral/bin/coral",
                "target": "local",
                "plugin": "/opt/coral/lib/coupling.so",
                "legacy_file_ports": "true",
                "node_id": "Coupling",
            }.items()
        }
        target = configuration(tree).targets["orchestrator::Coupling"]
        child = {"workflow": {"nodes": {}, "edges": {}}}
        node = {"type": "orchestrator::Coupling", "value": child}
        coupling = Stage("0", "0", target, node, {}, (True, 4, 1, "", ""))
        argv = stage_argv(coupling, str(self.jobs))
        self.assertIn("DEALIIX_MPI_ENABLED=true", argv)
        self.assertIn("DEALIIX_MPI_PROCESSES=4", argv)
        self.assertIn("DEALIIX_MPI_LAUNCHER=/bin/echo", argv)
        self.assertEqual(argv[4:9], [target.binary, "-p", target.plugin, "run", "network.json"])
        artifacts = materialize(coupling, {}, set())
        self.assertFalse(json.loads(artifacts["network.json"])["plugin"]["MPI"]["enabled"])

        coupling.resources = (False, 4, 1, "", "")
        argv = stage_argv(coupling, str(self.jobs))
        self.assertIn("DEALIIX_MPI_ENABLED=false", argv)
        self.assertIn("DEALIIX_MPI_PROCESSES=1", argv)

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

    def test_parent_workflow_inputs_materialize_child_parameter_files(self):
        settings = read(self.config)
        plugin = self.root / "plugin.so"
        plugin.touch()
        settings["Executables"]["Coral"] = {
            name: leaf(value, "[Anything]", "")
            for name, value in {
                "binary": "/bin/true",
                "target": "local",
                "legacy_file_ports": "true",
                "node_id": "Coral",
                "plugin": str(plugin),
            }.items()
        }
        config = configuration(settings)
        template = config.targets["orchestrator::Coral"]
        self.jobs.mkdir()
        source = self.jobs / "request.json"
        write(source, {"Time": {"Initial": leaf("0.0", "[Anything]", "")}})
        native_registry = {
            "std::string": {
                "type": "std::string",
                "node_type": "elementary_constructor",
                "arguments": [], "inputs": [], "outputs": [-1], "value": "",
            }
        }
        registry = describe(config, {
            name: native_registry if target == template else {}
            for name, target in config.targets.items()
        })
        path = ["Time", "Initial"]
        child = {
            "workflow": {"nodes": {"4": {
                "type": "std::string", "value": source.name,
                "parameter_bindings": {"exposures": [{
                    "path": path, "type": "string", "input": True, "output": False,
                }]},
            }}, "edges": {}}
        }
        self.write_graph(
            {
                "0": {"type": "std::string", "value": "0.25"},
                "1": {"type": "orchestrator::Coral", "node_type": "network", "value": child},
            },
            {"0": {
                "source": 0, "source_output": 0, "target": 1,
                "target_handle": "parameter-input-" + quote(json.dumps(["$workflow", "4", *path])),
            }},
        )
        document = read(self.network)
        _, stages, dependencies, definitions, occupied, _ = plan(
            document, config, registry, None
        )
        files = materialize(stages["1"], definitions["1"], occupied)
        output = json.loads(files["parameter-1_4.json"])
        self.assertEqual(output["Time"]["Initial"]["value"], "0.25")
        self.assertEqual(read(source)["Time"]["Initial"]["value"], "0.0")
        self.assertEqual(dependencies, {"1": set()})
        run_graph = json.loads(files["network.json"])
        self.assertEqual(run_graph["workflow"]["nodes"]["4"]["value"], "parameter-1_4.json")
        self.assertNotIn("parameter_bindings", run_graph["workflow"]["nodes"]["4"])

        request = {"action": "prepare", "files": {
            "parameters.prm": "subsection Time\n  set Initial = 0.0\nend\n",
            "other.txt": "keep this companion file",
        }}
        write(source, request)
        files = materialize(stages["1"], definitions["1"], occupied)
        output = json.loads(files["parameter-1_4.json"])
        self.assertEqual(output["action"], "prepare")
        self.assertEqual(output["files"]["other.txt"], request["files"]["other.txt"])
        self.assertIn("set Initial = 0.25", output["files"]["parameters.prm"])
        self.assertEqual(read(source), request)

        document["workflow"]["nodes"]["0"] = {"type": "int", "value": "2"}
        with self.assertRaisesRegex(Error, "incompatible or repeated input"):
            plan(document, config, registry, None)

    def test_delegated_coral_strings_resolve_connected_file_aliases(self):
        tree = read(self.config)
        tree["Executables"]["Coral"] = {
            key: leaf(value, "[Anything]", "") for key, value in {
                "binary": "/bin/true", "plugin": str(self.root / "fixture.so"),
                "target": "local", "node_id": "Coral",
            }.items()
        }
        config = configuration(tree)
        key = "orchestrator::Coral"
        native = {"std::string": {
            "type": "std::string", "node_type": "elementary_constructor",
            "arguments": [], "inputs": [], "outputs": [-1], "value": "",
        }}
        registry = describe(config, {name: native if name == key else {} for name in config.targets})
        templates = registry[key]["file_references"]
        child = {"workflow": {"nodes": {
            "0": {"type": "std::string", "value": templates["inputs"].replace("{id}", "settings")},
            "1": {"type": "std::string", "value": templates["outputs"].replace("{id}", "mesh")},
        }, "edges": {}}}
        stage_node = {"type": key, "node_type": "network", "value": child,
                      "file_inputs": [{"id": "settings"}], "file_outputs": [{"id": "mesh"}]}
        from file_ports import ordered_file_inputs, instance_file_outputs
        ports = instance_file_outputs(ordered_file_inputs(registry[key], stage_node["file_inputs"]),
                                      stage_node["file_outputs"])
        stage_node.update({field: ports[field] for field in ("arguments", "inputs", "outputs")})
        for settings in ("case.prm", "renamed.prm"):
            self.write_graph(
                {"0": file_node(settings, input_file=True), "1": stage_node,
                 "2": file_node("mesh.vtk", output_file=True, location="rundir")},
                {"0": linkage(0, 1), "1": linkage(1, 2)},
            )
            _, stages, _, definitions, occupied, _ = plan(read(self.network), config, registry, None)
            files = materialize(stages["1"], definitions["1"], occupied)
            files, _ = resolve_references(stages["1"], files, [], "example-run")
            nodes = json.loads(files["network.json"])["workflow"]["nodes"]
            self.assertEqual(nodes["0"]["value"], str(self.jobs / settings))
            self.assertEqual(nodes["1"]["value"], str(self.jobs / "example-run" / "1" / "mesh.vtk"))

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

    def test_slurm_job_attributes_a_missing_input_found_after_queuing(self):
        class LocalSlurm(Machine):
            def call(self, argv, *args, **kwargs):
                if argv[0] == "sbatch":
                    return subprocess.CompletedProcess(argv, 0, stdout=b"42\n")
                return super().call(argv, *args, **kwargs)

        target = configuration(read(self.config)).targets["orchestrator::Success"]
        stage = Stage(
            "0", "0", target, {"type": "orchestrator::Success"},
            {}, (False, 1, 1, "", ""),
            inputs={
                "optional.txt": FileBinding("1", "optional.txt", "workdir", True),
                "required.txt": FileBinding("2", "required.txt", "workdir", False),
            },
        )
        machine = LocalSlurm(target)
        inputs = {name: str(self.root / name) for name in stage.inputs}
        self.assertEqual(
            submit_slurm(stage, machine, str(self.root), ["exit", "0"], [], inputs),
            "42",
        )
        result = subprocess.run(
            ["sh", "job.sh"], cwd=self.root, capture_output=True, check=False
        )
        self.assertEqual(result.returncode, 1)
        failure = slurm_input_failure(stage, machine, str(self.root), inputs)
        self.assertEqual((failure["code"], failure["qualified_id"]), ("missing_input", "2"))

    def test_stream_copy_reports_failure_on_either_side(self):
        directory = self.root / "stage"
        directory.mkdir()
        copied = directory / "copied"
        reader = [
            sys.executable,
            "-c",
            "import sys; sys.stdout.write('partial'); sys.exit(7)",
        ]
        writer = [
            sys.executable,
            "-c",
            "import sys; from pathlib import Path; Path(sys.argv[1]).write_bytes(sys.stdin.buffer.read())",
            str(copied),
        ]
        self.assertEqual(stream_copy([reader, writer], directory), 7)

        reader = [sys.executable, "-c", "import time; time.sleep(60)"]
        writer = [sys.executable, "-c", "import sys; sys.exit(8)"]
        self.assertEqual(stream_copy([reader, writer], directory), 8)

    def test_slurm_hold_preserves_job_id_and_leaves_existing_hold_alone(self):
        commands = []

        class Slurm:
            def call(self, argv, **kwargs):
                commands.append(argv)
                return subprocess.CompletedProcess(argv, 0)

        machine = Slurm()
        own = SlurmHold()
        sync_slurm_hold(machine, "42", "PENDING", "Dependency", "100", True, own)
        self.assertTrue(own.owned)
        self.assertFalse(own.confirmed)
        sync_slurm_hold(machine, "42", "PENDING", "JobHeldUser", "0", True, own)
        self.assertTrue(own.confirmed)
        sync_slurm_hold(machine, "42", "PENDING", "JobHeldUser", "0", False, own)
        self.assertFalse(own.owned)
        preexisting = SlurmHold()
        sync_slurm_hold(machine, "43", "PENDING", "JobHeldAdmin", "0", True, preexisting)
        self.assertTrue(preexisting.confirmed)
        sync_slurm_hold(machine, "43", "PENDING", "JobHeldAdmin", "0", False, preexisting)
        sync_slurm_hold(machine, "44", "RUNNING", "None", "100", True, SlurmHold())
        self.assertEqual(commands, [["scontrol", "hold", "42"], ["scontrol", "release", "42"]])


if __name__ == "__main__":
    unittest.main()
