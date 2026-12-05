"""Validate the workflow protocol and resolve the network into execution stages."""

import hashlib
import json
import posixpath
import re
import tempfile
from collections import Counter
from collections.abc import Mapping
from copy import deepcopy
from dataclasses import dataclass, replace
from dataclasses import field as dataclass_field
from graphlib import CycleError, TopologicalSorter
from pathlib import Path, PurePosixPath
from urllib.parse import unquote

from public_registry import public_registry

from jsonschema import Draft202012Validator
from jsonschema.exceptions import best_match
from referencing import Registry, Resource
from rfc8785 import dumps as canonical_json

SCHEMAS = Path(__file__).resolve().parents[2] / "schemas"
SCHEMA_DOCUMENTS = {
    path.name.removesuffix(".schema.json"): json.loads(path.read_text())
    for path in SCHEMAS.glob("*.schema.json")
}
SCHEMA_REGISTRY = Registry().with_resources(
    (document["$id"], Resource.from_contents(document))
    for document in SCHEMA_DOCUMENTS.values()
)
IDENTITY = {"id": "orchestrator"}
VERSION = 1
BACKEND_VERSION = "1"
OPERATIONS = [
    "describe", "configure", "validate", "submit", "status", "logs", "outputs",
    "cancel", "pause", "resume", "replay", "migrate", "artifact",
    "read_parameters", "write_parameters",
]
WORKFLOW_OPERATIONS = ["list_workflows", "read_workflow", "write_workflow"]
DIRECTORY_VARIABLES = ("workdir", "rundir", "workflowdir")
ID = re.compile(r"[A-Za-z][A-Za-z0-9_-]*")
NODE_ID = re.compile(r"[A-Za-z][A-Za-z0-9_-]*(?:::[A-Za-z][A-Za-z0-9_-]*)*")
REGISTRY_LABELS = (
    "display_name", "palette_section", "palette_subsection", "class_name",
    "overload_group", "variant_name",
)
QID = re.compile(r"[A-Za-z0-9_-]+")
POSITIVE = "[Integer range 1...2147483647 (inclusive)]"
CONTROL = "orchestrator::dependency"
FILE_TYPE = "orchestrator::GenericFile"
LOCAL_FILE = "orchestrator::LocalFile"
REMOTE_FILE = "orchestrator::RemoteFile"
FILE_TYPES = {FILE_TYPE, LOCAL_FILE, REMOTE_FILE}
TRANSFER_TYPE = "orchestrator::Transfer"
SELECTION_TYPE = "orchestrator::Selection"
LITERAL_DEFAULTS = {"bool": "false", "int": "0", "double": "0", "std::string": ""}
VALUE_TYPES = {*LITERAL_DEFAULTS, SELECTION_TYPE}
FILE_PORT = "orchestrator::file"


class Error(Exception):
    def __init__(self, code, message, *, qualified_id=None):
        super().__init__(message)
        self.code = code
        self.qualified_id = qualified_id


def diagnostic(error, default_code):
    result = {"code": getattr(error, "code", default_code), "message": str(error)}
    if getattr(error, "qualified_id", None) is not None:
        result["qualified_id"] = error.qualified_id
    if getattr(error, "partial", None):
        result["partial"] = error.partial
    if getattr(error, "node_path", None):
        result["node_path"] = error.node_path
    return result


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def write(path, document):
    with tempfile.NamedTemporaryFile(
        mode="w",
        encoding="utf-8",
        dir=path.parent,
        prefix=f".{path.name}-",
        delete=False,
    ) as file:
        temporary = Path(file.name)
        try:
            file.write(encode(document))
            file.close()
            temporary.replace(path)
        finally:
            temporary.unlink(missing_ok=True)


def encode(document):
    return json.dumps(document, indent=2, allow_nan=False) + "\n"


def check(schema, document, code):
    name, _, fragment = schema.partition("#")
    schema_document = SCHEMA_DOCUMENTS[name]
    if fragment:
        schema_document = {"$ref": f"{schema_document['$id']}#{fragment}"}
    validator = Draft202012Validator(schema_document, registry=SCHEMA_REGISTRY)
    error = best_match(validator.iter_errors(document))
    if error:
        raise Error(code, f"{error.json_path}: {error.message}")


def leaf(value, pattern, documentation):
    return {
        "value": value,
        "default_value": value,
        "pattern": pattern,
        "pattern_description": pattern,
        "documentation": documentation,
    }


def values(tree):
    return {
        key: item["value"] if isinstance(item.get("value"), str) else values(item)
        for key, item in tree.items()
        if key != "__extra"
    }


def clean_parameters(tree):
    return {
        key: clean_parameters(value) if isinstance(value, dict) else value
        for key, value in tree.items()
        if key != "__extra"
    }


def absolute(path, label):
    if (not isinstance(path, str) or not path or any(ch in path for ch in "\x00\r\n")
        or not PurePosixPath(path).is_absolute()):
        raise Error("invalid_configuration", f"{label} must be an absolute path")
    return path


def positive(value, label, maximum=2147483647):
    if not re.fullmatch(r"[0-9]{1,10}", value) or not 1 <= int(value) <= maximum:
        raise Error(
            "invalid_configuration", f"{label} must be an integer from 1 to {maximum}"
        )
    return int(value)


@dataclass(frozen=True)
class Target:
    name: str
    binary: str
    directory: str
    plugin: str
    plugin_id: str
    launcher: str
    scheduler: str
    ssh: dict
    parameter_file: str
    parameter_template: str
    argv: list[str] | None = None
    environment: dict[str, str] = dataclass_field(default_factory=dict)
    mpi_mode: str = "backend"
    display_name: str = ""
    registry_labels: dict[str, str] = dataclass_field(default_factory=dict)
    workflow_directory: str = ""
    run_directory: str = ""
    parameter_directory: str = ""
    slurm: dict = dataclass_field(default_factory=dict)
    mpi_enabled: str = "false"
    mpi_processes: str = "1"
    allow_exclusive: bool = False
    visualizer_root: str = ""
    script_directory: str = ""
    host_name: str = ""
    script_path: str = ""
    parameter_generator: bool = False

    @property
    def run_root(self):
        return self.run_directory or self.directory

    @property
    def kind(self):
        return "coral" if self.plugin else "executable"

    @property
    def node_type(self):
        return "network" if self.plugin else "void_function"


@dataclass(frozen=True)
class Host:
    name: str
    ssh: dict
    workdir: str
    rundir: str
    workflowdir: str
    parameter_directory: str
    scheduler: str
    launcher: str
    coral_mpi_mode: str
    slurm: dict
    visualizer_root: str
    display_name: str = ""


@dataclass(frozen=True)
class WorkflowLocation:
    label: str
    directory: str
    writable: bool
    target: Host


@dataclass
class Configuration:
    tree: dict
    runs_directory: Path
    targets: dict
    workflow_locations: dict[str, WorkflowLocation]
    hosts: dict[str, Host]
    section_renames: list = dataclass_field(default_factory=list)


def ssh_settings(name, ssh):
    if not isinstance(ssh, dict) or ssh.keys() - {
        "host", "user", "port", "identity_file", "known_hosts_file",
    }:
        raise Error("invalid_configuration", f"{name}: invalid ssh section")
    host, user = ssh.get("host", ""), ssh.get("user", "")
    if (not all(isinstance(value, str) for value in ssh.values())
        or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.:-]*", host)
        or user and not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.-]*", user)):
        raise Error("invalid_configuration", f"{name}: invalid SSH host or user")
    positive(ssh.get("port", "22"), f"{name}.ssh.port", 65535)
    for field in ("identity_file", "known_hosts_file"):
        if ssh.get(field):
            absolute(ssh[field], f"{name}.ssh.{field}")
    return ssh


def mpi_launcher(value, label):
    if not value or any(char in value for char in "\0\r\n") or (
        "/" in value and not PurePosixPath(value).is_absolute()
    ):
        raise Error("invalid_configuration", f"{label}: expected a command or absolute path")
    return value


def slurm_settings(settings, label):
    nodes = positive(settings.get("nodes", "1"), f"{label}.nodes")
    partition = settings.get("partition", "")
    limit = settings.get("time_limit", "00:10:00")
    if not re.fullmatch(r"[A-Za-z0-9_.,-]*", partition) or not re.fullmatch(
        r"(?:[0-9]+-)?[0-9]+(?::[0-5]?[0-9]){0,2}", limit
    ):
        raise Error("invalid_configuration", f"{label}: invalid partition or time limit")
    return nodes, partition, limit


def structured_hosts(group):
    if not isinstance(group, dict):
        raise Error("invalid_configuration", "Hosts must be a section")
    hosts = {}
    for name, record in group.items():
        if (not ID.fullmatch(name) or len(name) > 64 or not isinstance(record, dict)
            or record.keys() - {"address", "display_name", "ssh", "workdir", "rundir", "workflowdir", "visualizer_root",
                                "parameter_directory", "scheduler", "mpi", "slurm", "workflow_locations"}
            or any(not isinstance(value, str) for key, value in record.items()
                   if key not in {"ssh", "mpi", "slurm", "workflow_locations"})):
            raise Error("invalid_configuration", f"Invalid Hosts section {name!r}")
        address = record.get("address", "")
        options = record.get("ssh", {})
        if not isinstance(options, dict) or "host" in options or (not address and options):
            raise Error("invalid_configuration", f"Hosts.{name}: set address separately from SSH options")
        ssh = ssh_settings(f"Hosts.{name}", {**options, "host": address}) if address else {}
        workflow = record.get("workflowdir", "")
        parameters = record.get("parameter_directory", "")
        visualizer = record.get("visualizer_root", "")
        label = f"Hosts.{name}"
        scheduler = record.get("scheduler", "none")
        if scheduler not in {"none", "slurm"}:
            raise Error("invalid_configuration", f"{label}.scheduler must be none or slurm")
        mpi = record.get("mpi", {})
        if (not isinstance(mpi, dict) or mpi.keys() - {"launcher", "coral_mode"}
            or any(not isinstance(value, str) for value in mpi.values())):
            raise Error("invalid_configuration", f"{label}: invalid MPI settings")
        launcher = mpi_launcher(
            mpi.get("launcher", "srun" if scheduler == "slurm" else "mpirun"),
            f"{label}.mpi.launcher",
        )
        coral_mode = mpi.get("coral_mode", "backend")
        if coral_mode not in {"backend", "application"}:
            raise Error("invalid_configuration", f"{label}.mpi.coral_mode must be backend or application")
        slurm = record.get("slurm", {})
        if (not isinstance(slurm, dict) or slurm.keys() - {"nodes", "partition", "time_limit"}
            or any(not isinstance(value, str) for value in slurm.values())
            or ("slurm" in record and scheduler != "slurm")):
            raise Error("invalid_configuration", f"{label}: invalid Slurm settings")
        if scheduler == "slurm":
            slurm_settings(slurm, f"{label}.slurm")
        hosts[name] = Host(
            name, ssh,
            absolute(record.get("workdir"), f"Hosts.{name}.workdir"),
            absolute(record.get("rundir"), f"Hosts.{name}.rundir"),
            absolute(workflow, f"Hosts.{name}.workflowdir") if workflow else "",
            absolute(parameters, f"Hosts.{name}.parameter_directory") if parameters else "",
            scheduler, launcher, coral_mode, slurm,
            absolute(visualizer, f"{label}.visualizer_root") if visualizer else "",
            record.get("display_name", "").strip(),
        )
    return hosts


def configuration(tree):
    if (
        isinstance(tree, dict)
        and isinstance(tree.get("backend"), dict)
        and isinstance(tree["backend"].get("id"), str)
    ):
        check("backend-settings", tree, "invalid_configuration")
        backend = tree["backend"]
        if (
            backend["id"] != IDENTITY["id"]
            or "plugin" in backend
            or backend.get("version", BACKEND_VERSION) != BACKEND_VERSION
            or backend.get("plugins")
        ):
            raise Error("incompatible_backend", "Settings target a different backend")
        tree = tree["configuration"]
    check("parameters", tree, "invalid_configuration")
    settings = values(tree)
    settings.setdefault("Parameters", {})
    root = Path(absolute(settings.pop("runs_directory", ""), "runs_directory"))
    if settings.keys() != {"Hosts", "Executables", "Parameters"} or any(
        not isinstance(settings[key], dict) for key in ("Executables", "Parameters")
    ):
        raise Error("invalid_configuration", "Use Hosts, Executables and optional Parameters sections, with workflow locations under Hosts")
    hosts = structured_hosts(settings["Hosts"])
    for host in hosts.values():
        if not host.ssh and Path(host.rundir).resolve() == root.resolve():
            raise Error("invalid_configuration", f"Hosts.{host.name}.rundir needs its own directory, distinct from runs_directory")
    targets = {}
    for name, target in settings["Executables"].items():
        if not ID.fullmatch(name) or not isinstance(target, dict):
            raise Error("invalid_configuration", f"Invalid target section {name!r}")
        host_name = target.get("target")
        if not isinstance(host_name, str) or host_name not in hosts:
            raise Error("invalid_configuration", f"Executables.{name}.target must name a Hosts section")
        host = hosts[host_name]
        unknown = target.keys() - {
            "target",
            "binary",
            "node_id",
            "file_target_id",
            *REGISTRY_LABELS,
            "plugin",
            "plugin_id",
            "mpi_enabled",
            "mpi_processes",
            "allow_exclusive",
            "parameter_file",
            "parameter_template",
            "script_directory",
            "argv",
            "environment",
        }
        if unknown:
            raise Error(
                "invalid_configuration", f"{name}: unknown settings {sorted(unknown)}"
            )
        if any(
            not isinstance(value, str)
            for key, value in target.items()
            if key not in {"argv", "environment"}
        ):
            raise Error("invalid_configuration", f"{name}: expected parameter leaves")
        environment = target.get("environment", {})
        if not isinstance(environment, dict) or any(
            not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", key)
            or not isinstance(value, str) or "\0" in value
            for key, value in environment.items()
        ):
            raise Error("invalid_configuration", f"{name}: invalid environment section")
        plugin = target.get("plugin", "")
        plugin_id = target.get("plugin_id", "")
        if plugin:
            absolute(plugin, f"{name}.plugin")
            if plugin_id and not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*", plugin_id):
                raise Error(
                    "invalid_configuration", f"{name}: invalid logical plugin_id"
                )
        elif plugin_id:
            raise Error("invalid_configuration", f"{name}: plugin_id requires a plugin")
        template = target.get("parameter_template", "")
        script_directory = target.get("script_directory", "")
        parameter_file = target.get("parameter_file", "parameters.json")
        if script_directory:
            absolute(script_directory, f"{name}.script_directory")
            if plugin or "argv" in target:
                raise Error(
                    "invalid_configuration",
                    f"{name}: script_directory requires a standalone interpreter without fixed argv",
                )
        if template:
            absolute(template, f"{name}.parameter_template")
        if plugin and (template or "parameter_file" in target or "argv" in target):
            raise Error(
                "invalid_configuration",
                f"{name}: executable parameters and argv are for standalone programs",
            )
        if parameter_file and (
            not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*", parameter_file)
            or not parameter_file.endswith((".json", ".prm"))
        ):
            raise Error(
                "invalid_configuration",
                f"{name}: expected a plain .json or .prm parameter filename",
            )
        argv = None
        if "argv" in target:
            arguments = target["argv"]
            if not isinstance(arguments, dict) or arguments.keys() != {
                str(index) for index in range(len(arguments))
            }:
                raise Error(
                    "invalid_configuration",
                    f"{name}.argv must be a section indexed consecutively from 0",
                )
            argv = [arguments[str(index)] for index in range(len(arguments))]
            if any(not isinstance(arg, str) or "\x00" in arg for arg in argv):
                raise Error(
                    "invalid_configuration",
                    f"{name}.argv must contain text leaves without NUL",
                )
            if "{parameters_file}" in argv and not parameter_file:
                raise Error(
                    "invalid_configuration",
                    f"{name}.argv uses {{parameters_file}} but parameter_file is empty",
                )
        enabled = target.get("mpi_enabled", "false")
        processes = target.get("mpi_processes", "1")
        if enabled not in {"true", "false"}:
            raise Error("invalid_configuration", f"{name}.mpi_enabled must be true or false")
        allow_exclusive = target.get("allow_exclusive", "false")
        if allow_exclusive not in {"true", "false"}:
            raise Error("invalid_configuration", f"{name}.allow_exclusive must be true or false")
        positive(processes, f"{name}.mpi_processes")
        node_id = target.get("node_id", "")
        if not NODE_ID.fullmatch(node_id):
            raise Error("invalid_configuration", f"{name}: invalid node_id")
        key = f"orchestrator::{node_id}"
        if key in FILE_TYPES or key in {TRANSFER_TYPE, SELECTION_TYPE} or key in targets:
            raise Error("invalid_configuration", f"{name}: duplicate node type {key}")
        file_target_id = target.get("file_target_id", node_id)
        if not NODE_ID.fullmatch(file_target_id):
            raise Error("invalid_configuration", f"{name}: invalid file_target_id")
        registry_labels = {field: target[field].strip() for field in REGISTRY_LABELS
                           if field != "display_name" and target.get(field, "").strip()}
        registry_labels.setdefault("palette_subsection", host.display_name or host.name)
        targets[key] = Target(
            file_target_id,
            absolute(target.get("binary"), f"{name}.binary"),
            host.workdir,
            plugin,
            plugin_id,
            host.launcher,
            host.scheduler,
            host.ssh,
            parameter_file,
            template,
            argv,
            environment,
            host.coral_mpi_mode if plugin else "backend",
            target.get("display_name", "").strip(),
            registry_labels,
            workflow_directory=host.workflowdir,
            run_directory=host.rundir,
            parameter_directory=host.parameter_directory,
            slurm=host.slurm,
            mpi_enabled=enabled,
            mpi_processes=processes,
            allow_exclusive=allow_exclusive == "true",
            visualizer_root=host.visualizer_root,
            script_directory=script_directory,
            host_name=host.name,
        )
    for name, spec in settings["Parameters"].items():
        label = f"Parameters.{name}"
        key = f"orchestrator::{name}"
        if not ID.fullmatch(name) or key in {*targets, *FILE_TYPES, TRANSFER_TYPE, SELECTION_TYPE}:
            raise Error("invalid_configuration", f"{label}: invalid or duplicate node type")
        if not isinstance(spec, dict) or spec.keys() - {"target", "template", "filename"} or any(
            not isinstance(value, str) for value in spec.values()
        ):
            raise Error("invalid_configuration", f"{label}: expected target, template and filename settings")
        host_name = spec.get("target", "")
        host = hosts.get(host_name)
        if host_name and host is None:
            raise Error("invalid_configuration", f"{label}.target must name a Hosts section")
        template = spec.get("template", "")
        if template:
            absolute(template, f"{label}.template")
        suffix = PurePosixPath(template).suffix if template else ".json"
        filename = spec.get("filename", f"parameters{suffix}")
        formats = {".json", ".prm", ".yaml", ".yml"}
        if suffix not in formats or PurePosixPath(filename).suffix not in formats or not re.fullmatch(
            r"[A-Za-z0-9][A-Za-z0-9_.-]*", filename
        ):
            raise Error("invalid_configuration", f"{label}: expected a JSON, PRM or YAML template and a plain output filename")
        targets[key] = Target(
            name=name, binary="", directory=host.workdir if host else str(root / "files"),
            plugin="", plugin_id="", launcher="", scheduler="none", ssh=host.ssh if host else {},
            parameter_file=filename, parameter_template=template, parameter_generator=True,
            registry_labels={"palette_subsection": host.display_name or host.name} if host else {},
            run_directory=host.rundir if host else "", host_name=host_name,
            workflow_directory=host.workflowdir if host else "", visualizer_root=host.visualizer_root if host else "",
        )
    names = {target.name: target for target in targets.values()}
    if len(names) != len(targets):
        raise Error("invalid_configuration", "Duplicate file target identity")
    locations = host_workflow_locations(settings["Hosts"], hosts)
    pattern = r"^[A-Za-z][A-Za-z0-9_-]*$"
    references = [["Executables", "*", "target"]]
    if "Parameters" in tree:
        references.append(["Parameters", "*", "target"])
    section_renames = [
        {"path": ["Hosts"], "key_pattern": pattern,
         "references": references},
        {"path": ["Executables"], "key_pattern": pattern},
    ]
    if "Parameters" in tree:
        section_renames.append({"path": ["Parameters"], "key_pattern": pattern})
    return Configuration(tree, root, targets, locations, hosts, section_renames)


def host_workflow_locations(records, hosts):
    locations = {}
    for host in hosts.values():
        record = records[host.name]
        collections = record.get("workflow_locations", {})
        if not isinstance(collections, dict):
            raise Error("invalid_configuration", f"Hosts.{host.name}.workflow_locations must be a section")
        for name, location in collections.items():
            if (not ID.fullmatch(name) or len(name) > 64 or name in locations
                or not isinstance(location, dict)
                or location.keys() - {"directory", "label", "writable"}
                or any(not isinstance(value, str) for value in location.values())):
                raise Error("invalid_configuration", f"Hosts.{host.name}: invalid or duplicate workflow location {name!r}")
            writable = location.get("writable", "false")
            label = location.get("label", name).strip()
            if writable not in {"true", "false"} or not label or len(label) > 120:
                raise Error("invalid_configuration", f"Invalid settings for workflow location {name!r}")
            directory = location.get("directory", host.workflowdir)
            locations[name] = WorkflowLocation(
                label, absolute(directory, f"{name}.directory"), writable == "true", host,
            )
    if all("workflow_locations" not in record for record in records.values()):
        return {host.name: WorkflowLocation(host.name, host.workflowdir, False, host)
                for host in hosts.values() if host.workflowdir}
    if len(locations) > 64:
        raise Error("invalid_configuration", "Too many workflow locations")
    return locations


def run_policy():
    return leaf(
        "always",
        "[Selection always|if_missing ]",
        "Reuse permanent outputs if their checksums and the effective inputs match a successful run.",
    )


def defaults(target, parameters, hosts):
    if target.parameter_generator:
        return {"run_policy": run_policy(), "parameters": parameters}
    mpi_help = (
        "Let the application called by the CORAL workflow launch MPI."
        if target.mpi_mode == "application"
        else "Launch the program through MPI."
    )
    result = {
        "run_policy": run_policy(),
        "mpi_enabled": leaf(target.mpi_enabled, "[Bool]", mpi_help),
        "mpi_processes": leaf(target.mpi_processes, POSITIVE, "Total MPI ranks when MPI is enabled."),
    }
    if target.allow_exclusive:
        result["exclusive"] = leaf(
            "false", "[Bool]", "Run this stage without any other active stage in the workflow."
        )
    if target.kind == "executable" and target.parameter_file:
        result["parameters"] = parameters
    if target.script_directory:
        result.update(
            host=leaf(target.host_name, f"[Selection {'|'.join(hosts)} ]", "Execution host."),
            script=leaf("", "[Anything]", "Python script relative to the configured script directory."),
            arguments=leaf("[]", "[Anything]", "JSON array with one string per argument."),
        )
    return result


def describe(config, discovery, progress=None):
    """Build the registry from target results, supplied as a mapping or completion stream."""
    registry = {
        "__backend": {
            **IDENTITY,
            "version": BACKEND_VERSION,
            "operations": OPERATIONS + (
                [operation for operation in WORKFLOW_OPERATIONS
                 if operation != "write_workflow" or any(location.writable for location in config.workflow_locations.values())]
                if config.workflow_locations else []
            ),
            **({"configuration_section_renames": config.section_renames} if config.section_renames else {}),
            "workflow_locations": [
                {"id": name, "label": location.label, "writable": location.writable}
                for name, location in config.workflow_locations.items()
            ],
            "configuration_digest": configuration_digest(config),
            "configuration": config.tree,
            "configuration_file": True,
        }
    }
    for type_name, value in LITERAL_DEFAULTS.items():
        registry[type_name] = {
            "type": type_name,
            "node_type": "elementary_constructor",
            "arguments": [],
            "inputs": [],
            "outputs": [-1],
            "value": value,
        }
    registry["bool"]["display_name"] = "Option"
    registry["std::string"]["display_name"] = "string"
    file_definition = {
        "type": FILE_TYPE,
        "palette_section": "Orchestrator",
        "node_type": "void_function",
        "arguments": [
            {"name": "Produced by", "type": FILE_PORT, "connection_type": "input"},
            {"name": "Read by", "type": FILE_PORT, "connection_type": "output"},
        ],
        "inputs": [0],
        "outputs": [1],
    }
    registry[FILE_TYPE] = {
        **file_definition,
        "display_name": "GenericFile",
        "configuration": {
            "path": leaf("", "[Anything]", "Path relative to the selected directory."),
            "input_file": leaf("true", "[Bool]", "The file is read by a stage."),
            "output_file": leaf("false", "[Bool]", "The file is written by a stage."),
            "optional": leaf("false", "[Bool]", "Allow the file to be absent."),
            "location": leaf(
                "workdir",
                "[Selection workdir|rundir|workflowdir ]",
                "File lifetime and root directory.",
            ),
        },
        "configuration_exposable": True,
        "hidden": True,
    }
    for file_type, remote in ((LOCAL_FILE, False), (REMOTE_FILE, True)):
        display = file_type.split("::")[-1]
        definition = {**file_definition, "type": file_type}
        names = sorted(
            target.name
            for target in config.targets.values()
            if bool(target.ssh) == remote
        )
        registry[file_type] = {
            **definition,
            "display_name": display,
            "configuration": {
                **registry[FILE_TYPE]["configuration"],
                "target": leaf(
                    "auto",
                    "[Selection " + "|".join(["auto", *names]) + " ]",
                    "Working directory and connection used for this file.",
                ),
            },
            "configuration_exposable": True,
        }
    transfer = {
        **file_definition,
        "type": TRANSFER_TYPE,
        "arguments": [
            {"name": "Source file", "type": FILE_PORT, "connection_type": "input"},
            {
                "name": "Destination file",
                "type": FILE_PORT,
                "connection_type": "output",
                "max_connections": 1,
            },
        ],
    }
    registry[TRANSFER_TYPE] = {
        **transfer,
        "display_name": "Transfer",
        "configuration": {"run_policy": run_policy()},
    }
    registry[SELECTION_TYPE] = {
        "type": SELECTION_TYPE,
        "palette_section": "Orchestrator",
        "display_name": "Selection",
        "selection_source": True,
        "value": "first",
        "node_type": "void_function",
        "arguments": [{
            "name": "Selected value", "type": "selection", "choices": ["first", "second"], "connection_type": "output",
            "configuration_path": ["choice"],
        }],
        "inputs": [],
        "outputs": [0],
        "configuration": {
            "options": leaf("first | second", "[Anything]", "Separate choices with |."),
            "choice": {
                **leaf("first", "[Anything]", "Value sent to connected configuration inputs."),
                "selection_options": "options",
            },
        },
    }
    if progress is not None:
        builtins = {key: value for key, value in registry.items() if key != "__backend"}
        check("registry", public_registry(builtins), "invalid_registry")
        progress(0, len(config.targets), public_registry(builtins))

    definitions = {}
    results = (
        ((key, discovery[key]) for key in config.targets)
        if isinstance(discovery, Mapping)
        else discovery
    )
    for key, discovered in results:
        target = config.targets[key]
        arguments = [
            {"name": "After", "type": CONTROL, "connection_type": "input", "max_connections": None},
            {"name": "Completed", "type": CONTROL, "connection_type": "output"},
            {"name": "Input files", "type": FILE_PORT, "connection_type": "input", "max_connections": None},
            {"name": "Output files", "type": FILE_PORT, "connection_type": "output",
             **({"max_connections": 1} if target.parameter_generator else {})},
        ]
        definition = {
            "type": key,
            "display_name": target.display_name or key.removeprefix("orchestrator::"),
            "node_type": target.node_type,
            "arguments": arguments,
            "inputs": [0] if target.parameter_generator else [0, 2],
            "outputs": [1, 3],
        }
        definition = {
            **definition,
            "configuration": defaults(target, {} if target.plugin else discovered, config.hosts),
            "configuration_exposable": True,
            **({"workflow_inputs": True} if target.plugin else {}),
        }
        definition.update(target.registry_labels)
        if "class_name" not in target.registry_labels:
            definition.setdefault("palette_section", "Orchestrator")
        if target.plugin:
            definition["value"] = {"registry": discovered}
        definitions[key] = definition
        if progress is not None:
            batch = {key: definition}
            check("registry", public_registry(batch), "invalid_registry")
            progress(len(definitions), len(config.targets), public_registry(batch))

    if progress is not None and len(definitions) < len(config.targets):
        progress(len(config.targets), len(config.targets), {})

    # Keep the complete reply in profile order regardless of how targets finish.
    registry.update({key: definitions[key] for key in config.targets if key in definitions})
    registry["__backend"]["registry_digest"] = digest(
        public_registry({key: value for key, value in registry.items() if not key.startswith("__")})
    )
    check("registry", public_registry(registry), "invalid_registry")
    return registry


def configuration_digest(config):
    return digest(config.tree)


def digest(document):
    return "sha256:" + hashlib.sha256(canonical_json(document)).hexdigest()


def migrate(document, config, registry):
    """Convert a legacy pipeline, or wrap a native graph for its configured engine."""
    header = {**IDENTITY, "registry_digest": registry["__backend"]["registry_digest"]}
    if "workflow" in document:
        check("network", document, "invalid_network")
        backend = document.get("backend", {}).get("id")
        if backend == IDENTITY["id"] or (not backend and all(
            node["type"] in registry for node in document["workflow"]["nodes"].values()
        )):
            return {"network": document, "changes": []}
        document = {"pipeline": {"nodes": [{
            "type": "coralStage", "id": "graph", "name": "Imported workflow", "graph": document,
        }], "edges": []}}
    try:
        pipeline = document["pipeline"]
        if not isinstance(pipeline["nodes"], list) or not isinstance(pipeline["edges"], list):
            raise ValueError("Expected legacy pipeline node and edge arrays")
        ids = {}
        nodes = {}
        for legacy in pipeline["nodes"]:
            old_id, kind = legacy["id"], legacy["type"]
            if old_id in ids or kind not in {"coralStage", "executableStage"}:
                raise ValueError("Expected unique legacy nodes of a supported kind")
            choices = legacy.get("config", {})
            coral = kind == "coralStage"
            plugin = legacy.get("graph", {}).get("backend", {}).get("plugin") if coral else None
            candidates = [
                (key, target) for key, target in config.targets.items()
                if (coral and target.plugin and (not plugin or target.plugin_id == plugin))
                or (not coral and not target.plugin and target.binary == choices.get("executablePath")
                    and target.parameter_file == choices.get("parametersFileName", target.parameter_file))
            ]
            if len(candidates) != 1:
                raise Error("import_target_required", f"Configure one matching target for {legacy.get('name', old_id)}")
            key, target = candidates[0]
            mpi = choices.get("useMpi", False)
            node_count = int(choices.get("nodes", 1)) if target.scheduler == "slurm" and mpi else 1
            instance = {
                "mpi_enabled": leaf(str(mpi).lower(), "[Bool]", ""),
                "mpi_processes": leaf(str(node_count * int(choices.get("tasksPerNode", 1)) if mpi else 1), POSITIVE, ""),
            }
            if not coral and target.parameter_file and legacy.get("parameters") is not None:
                instance["parameters"] = legacy["parameters"]
            index = ids[old_id] = len(nodes)
            nodes[str(index)] = {"type": key, "name": legacy.get("name", key), "configuration": instance}
            if "position" in legacy:
                nodes[str(index)]["position"] = legacy["position"]
            if coral:
                nodes[str(index)].update({
                    field: registry[key][field] for field in ("node_type", "arguments", "inputs", "outputs")
                }, value=legacy["graph"])
        edges = {
            str(index): {"source": ids[edge["source"]], "target": ids[edge["target"]], "source_output": 0, "target_input": 0}
            for index, edge in enumerate(pipeline["edges"])
        }
    except (KeyError, TypeError, ValueError, AttributeError) as error:
        raise Error("invalid_network", f"Invalid legacy workflow: {error}") from error
    network = {"version": VERSION, "backend": header, "workflow": {"nodes": nodes, "edges": edges}}
    check("network", network, "invalid_network")
    return {"network": network, "changes": [f"Converted {len(nodes)} stages and {len(edges)} ordering edges"]}


def merge_choices(template, supplied, label):
    check("parameters", supplied, "invalid_network")
    if supplied.keys() - template.keys() - {"__extra"}:
        raise Error(
            "invalid_configuration", f"{label}: unknown node configuration entries"
        )
    result = deepcopy(template)
    for key, entry in supplied.items():
        if key == "__extra":
            continue
        if key == "parameters" and not isinstance(entry.get("value"), str):
            result[key] = clean_parameters(entry)
        elif isinstance(result[key].get("value"), str) and isinstance(
            entry.get("value"), str
        ):
            result[key]["value"] = entry["value"]
        else:
            raise Error(
                "invalid_configuration", f"{label}.{key}: unexpected parameter shape"
            )
    return result


def resources(target, tree, label):
    choices = values(tree)
    enabled = choices["mpi_enabled"]
    if choices.get("exclusive", "false") not in {"true", "false"}:
        raise Error("invalid_configuration", f"{label}.exclusive must be true or false")
    if enabled not in {"true", "false"}:
        raise Error(
            "invalid_configuration", f"{label}.mpi_enabled must be true or false"
        )
    ranks = positive(choices["mpi_processes"], f"{label}.mpi_processes")
    mpi = enabled == "true"
    if target.scheduler != "slurm":
        return mpi, ranks, 1, "", ""
    nodes, partition, limit = slurm_settings(target.slurm, f"{label}.slurm")
    tasks = ranks if mpi else 1
    return mpi, ranks, min(nodes, tasks), partition, limit


def identify(network, prefix, seen):
    nodes = network["workflow"]["nodes"]
    for key, node in nodes.items():
        qid = node.setdefault("qualified_id", f"{prefix}{key}")
        if not QID.fullmatch(qid) or qid in seen:
            raise Error("invalid_network", f"Invalid or duplicate qualified_id {qid!r}")
        seen.add(qid)
        if node.get("node_type") == "network":
            identify(node["value"], f"{qid}_", seen)
        elif node.get("value") is None:
            node.pop("value", None)


def dependencies(workflow):
    nodes = workflow["nodes"]
    result = {key: set() for key in nodes}
    for key, edge in workflow["edges"].items():
        parent, child = str(edge["source"]), str(edge["target"])
        if parent not in nodes or child not in nodes:
            raise Error("invalid_edge", f"Edge {key}: endpoint does not exist")
        result[child].add(parent)
    try:
        TopologicalSorter(result).prepare()
    except CycleError as error:
        raise Error("cyclic_network", "The graph contains a cycle") from error
    return result


def validate_port_limits(workflow, registry):
    """Check positional endpoints and enforce the published upper bounds."""
    counts = Counter()
    for edge_id, edge in workflow["edges"].items():
        for endpoint, field, default in (("source", "outputs", None), ("target", "inputs", 1)):
            node_id = str(edge[endpoint])
            node = workflow["nodes"][node_id]
            definition = registry.get(node["type"])
            if definition is None:
                continue  # Membership is checked by the graph planner.
            index = edge["source_output" if endpoint == "source" else "target_input"]
            ports = definition[field]
            if index >= len(ports):
                raise Error("invalid_edge", f"Edge {edge_id}: unknown {endpoint} port",
                            qualified_id=node["qualified_id"])
            argument = ports[index]
            limit = definition["arguments"][argument].get("max_connections", default) if argument >= 0 else default
            key = endpoint, node_id, index
            counts[key] += 1
            if limit is not None and counts[key] > limit:
                raise Error("invalid_edge", f"Edge {edge_id}: {endpoint} port accepts at most {limit} connections",
                            qualified_id=node["qualified_id"])


def native_type_key(value):
    """Match native C++ type spelling across the supported CORAL registries."""
    value = re.sub(r"(?<![A-Za-z0-9_])const(?=[^A-Za-z0-9_])", "", value)
    value = re.sub(r"\s|__cxx11::|__1::", "", value).replace(",std::monostate", "")
    while (start := value.find("basic_string<char")) != -1:
        depth = 1
        for end in range(start + len("basic_string<"), len(value)):
            depth += (value[end] == "<") - (value[end] == ">")
            if depth == 0:
                value = value[:start] + "string" + value[end + 1:]
                break
        else:
            break
    return value


def native_graph(network, registry):
    """Check declared CORAL interfaces without evaluating solver nodes."""
    from workflow_groups import GROUP_TYPES, base_types, boundary, node_ports

    workflow = network["workflow"]
    order = TopologicalSorter(dependencies(workflow)).static_order()
    nodes = workflow["nodes"]
    definitions = {}
    ports = {}
    for key, node in nodes.items():
        qid = node["qualified_id"]
        definition = registry.get(node["type"])
        if node.get("node_type") == "network":
            if node["type"] not in GROUP_TYPES and definition is None:
                raise Error("unknown_node", f"{qid}: unknown CORAL subnetwork type {node['type']}",
                            qualified_id=qid)
            native_graph(node["value"], registry)
            if "arguments" not in node or any(arg["type"] == "selection" for arg in node["arguments"]):
                node = dict(node)
                boundary(node, registry, populate=True)
            definition = node
        elif definition is None:
            raise Error("unknown_node", f"{qid}: {node['type']} is absent from the CORAL registry",
                        qualified_id=qid)
        elif node.get("node_type", definition["node_type"]) != definition["node_type"]:
            raise Error("invalid_network", f"{qid}: node_type disagrees with the CORAL registry",
                        qualified_id=qid)
        if "choices" in node:
            if not definition.get("selection_source") or node.get("value") not in node["choices"]:
                raise Error("invalid_parameters", f"{qid}: invalid selection literal", qualified_id=qid)
        definitions[key] = definition
        # The registry owns positional ports. Saved occurrences own virtual ports.
        instance = {**node, **{field: definition[field] for field in ("arguments", "inputs", "outputs")}}
        for side, field, index, argument in node_ports(instance, registry):
            identity = unquote(index) if isinstance(index, str) else index
            ports[key, field, identity] = argument

    def endpoint(edge_id, edge, side, field):
        key = str(edge[side])
        field = field if field in edge else side + "_handle"
        index = edge[field]
        identity = unquote(index) if isinstance(index, str) else index
        port = key, field, identity
        argument = ports.get(port)
        directions = {"target": ("input", "pass_through"), "source": ("output", "pass_through")}
        if argument is None or argument.get("connection_type", directions[side][0]) not in directions[side]:
            raise Error("invalid_edge", f"CORAL edge {edge_id}: unknown {side} port {index}",
                        qualified_id=nodes[key]["qualified_id"])
        counts[port] += 1
        limit = argument.get("max_connections", 1 if side == "target" else None)
        if limit is not None and counts[port] > limit:
            raise Error("invalid_edge", f"CORAL edge {edge_id}: {side} port accepts at most {limit} connections",
                        qualified_id=nodes[key]["qualified_id"])
        return port

    counts = Counter()
    incoming = {key: [] for key in nodes}
    for edge_id, edge in workflow["edges"].items():
        source = endpoint(edge_id, edge, "source", "source_output")
        target = endpoint(edge_id, edge, "target", "target_input")
        incoming[target[0]].append((edge_id, source, target))

    resolved = {}
    for key in order:
        feeds = {}
        for edge_id, source, target in incoming[key]:
            provided, expected = ports[source], ports[target]
            if expected["type"] == "selection":
                from parameter_files import check_selection_edge
                check_selection_edge(provided.get("choices") if provided["type"] == "selection" else None,
                                     expected.get("choices", []), nodes[key]["qualified_id"])
            candidates = resolved.get(source, (provided["type"], *base_types(provided)))
            if native_type_key(expected["type"]) not in map(native_type_key, candidates):
                raise Error(
                    "invalid_edge",
                    f"CORAL edge {edge_id}: {provided['type']} is incompatible with {expected['type']}",
                    qualified_id=nodes[key]["qualified_id"],
                )
            if target[1] == "target_input":
                feeds.setdefault(definitions[key]["inputs"][target[2]], candidates)

        definition = definitions[key]
        for index, argument in enumerate(definition["outputs"]):
            if argument >= 0 and definition["arguments"][argument]["connection_type"] == "pass_through":
                if argument in feeds:
                    resolved[key, "source_output", index] = feeds[argument]


@dataclass
class Stage:
    key: str
    qid: str
    target: Target
    node: dict
    choices: dict
    resources: tuple
    inputs: dict = dataclass_field(default_factory=dict)
    outputs: dict = dataclass_field(default_factory=dict)
    workflow_inputs: dict = dataclass_field(default_factory=dict)

    @property
    def transfer(self):
        return self.node["type"] == TRANSFER_TYPE

    @property
    def exclusive(self):
        return self.choices.get("exclusive", {}).get("value") == "true"


@dataclass
class FileBinding:
    qid: str
    path: str
    location: str
    optional: bool
    producer_qid: str | None = None
    producer_workdir: str | None = None
    workflow_directory: str | None = None
    target: Target | None = None
    producer_run_root: str | None = None

    def final_path(self, run_id, consumer_workdir):
        workdir = self.producer_workdir or (
            self.target.directory if self.target else consumer_workdir
        )
        if self.location == "workflowdir":
            root = PurePosixPath(self.workflow_directory)
        elif self.location == "rundir":
            root = PurePosixPath(self.producer_run_root or workdir)
            root = root / run_id / self.producer_qid
        else:
            root = PurePosixPath(workdir)
        return str(root / self.path)


def local_file_target(config):
    return Target(
        name="local-files",
        binary="",
        directory=str(config.runs_directory / "files"),
        plugin="",
        plugin_id="",
        launcher="",
        scheduler="none",
        ssh={},
        parameter_file="",
        parameter_template="",
    )


def file_target(config, file_type, binding, requested, producer, consumers):
    qid = binding.qid
    native_readers = [stage.target for stage in consumers if not stage.transfer]
    if file_type == FILE_TYPE:
        if producer is not None and not producer.transfer:
            return producer.target
        if producer is not None or any(stage.transfer for stage in consumers):
            raise Error(
                "invalid_file",
                f"{qid}: use LocalFile or RemoteFile at a Transfer boundary",
                qualified_id=qid,
            )
        return None

    remote = file_type == REMOTE_FILE
    available = {
        target.name: target
        for target in config.targets.values()
        if bool(target.ssh) == remote
    }
    if producer is not None and not producer.transfer:
        target = producer.target
        if bool(target.ssh) != remote or requested not in {"auto", target.name}:
            raise Error(
                "invalid_file",
                f"{qid}: file target must match the producer's working directory",
                qualified_id=qid,
            )
        return target
    if requested != "auto":
        if requested not in available:
            raise Error(
                "invalid_file",
                f"{qid}: unknown or incompatible file target {requested!r}",
                qualified_id=qid,
            )
        return available[requested]

    nearby = [target for target in native_readers if bool(target.ssh) == remote]
    candidates = nearby or list(available.values())
    locations = {
        (
            tuple(sorted(target.ssh.items())),
            target.run_root if binding.location == "rundir" else target.directory,
        )
        for target in candidates
    }
    if len(locations) == 1:
        return candidates[0]
    if not remote and not nearby:
        return local_file_target(config)
    raise Error(
        "invalid_file",
        f"{qid}: choose a target to identify the file's working directory",
        qualified_id=qid,
    )


def file_declaration(node, definition, supplied, readers, writers):
    qid = node["qualified_id"]
    if (
        node.get("node_type", "void_function") != "void_function"
        or "value" in node
        or "parameter_bindings" in node
    ):
        raise Error(
            "invalid_network", f"{qid}: set file fields in configuration",
            qualified_id=qid,
        )
    options = values(merge_choices(definition["configuration"], supplied, qid))
    path = options["path"]
    location = options["location"]
    for keyword in DIRECTORY_VARIABLES:
        prefix = "{" + keyword + "}/"
        if path.startswith(prefix):
            location, path = keyword, path.removeprefix(prefix)
            break
    if (
        not path
        or any(ch in path for ch in "\x00\n\r{}\\")
        or PurePosixPath(path).is_absolute()
        or any(part in {"", ".", ".."} for part in path.split("/"))
    ):
        raise Error(
            "invalid_file", f"{qid}: specify a relative file path without traversal",
            qualified_id=qid,
        )
    flags = [options[name] for name in ("input_file", "output_file", "optional")]
    if any(value not in {"true", "false"} for value in flags):
        raise Error(
            "invalid_file", f"{qid}: file roles and optional must be true or false",
            qualified_id=qid,
        )
    input_file, output_file, optional = (value == "true" for value in flags)
    if location not in DIRECTORY_VARIABLES:
        raise Error(
            "invalid_file", f"{qid}: location must be workdir, rundir or workflowdir",
            qualified_id=qid,
        )
    if not input_file and not output_file:
        raise Error(
            "invalid_file", f"{qid}: select at least one file role", qualified_id=qid
        )
    if len(writers) != int(output_file):
        raise Error(
            "invalid_file",
            f"{qid}: an output needs exactly one producer and an input-only file needs none",
            qualified_id=qid,
        )
    if bool(readers) != input_file:
        raise Error(
            "invalid_file", f"{qid}: connect input files to their consumers",
            qualified_id=qid,
        )
    if not output_file and location == "rundir":
        raise Error(
            "invalid_file", f"{qid}: a rundir file needs a producer", qualified_id=qid
        )

    return FileBinding(qid, path, location, optional), options.get("target", "auto")


def bind_files(workflow, stages, registry, config, configuration_bindings):
    nodes = workflow["nodes"]
    files = {key: node for key, node in nodes.items() if node["type"] in FILE_TYPES}
    parents = {key: set() for key in stages}
    readers = {key: set() for key in files}
    writers = {key: set() for key in files}
    for key, edge in workflow["edges"].items():
        source, target = str(edge["source"]), str(edge["target"])
        ports = edge.get("source_output"), edge.get("target_input")
        producer = stages.get(source)
        consumer = stages.get(target)
        if (
            producer
            and consumer
            and not producer.transfer
            and not consumer.transfer
            and ports == (0, 0)
        ):
            parents[target].add(source)
        elif producer and target in files and ports == (int(not producer.transfer), 0):
            writers[target].add(source)
        elif source in files and consumer and ports == (0, int(not consumer.transfer)):
            readers[source].add(target)
        else:
            raise Error(
                "invalid_edge", f"Edge {key}: use the declared dependency or file ports"
            )

    destinations = set()
    for key, node in files.items():
        supplied = configuration_bindings.get(key, node.get("configuration", {}))
        binding, requested = file_declaration(
            node, registry[node["type"]], supplied, readers[key], writers[key]
        )
        producer_key = next(iter(writers[key]), None)
        producer = stages[producer_key] if producer_key is not None else None
        consumers = [stages[reader_key] for reader_key in sorted(readers[key])]
        target = file_target(
            config, node["type"], binding, requested, producer, consumers
        )
        binding.target = target
        if binding.location == "workflowdir":
            stage_targets = [producer.target] if producer and not producer.transfer else [
                stage.target for stage in consumers if not stage.transfer
            ]
            directories = {item.workflow_directory for item in ([target] if target else stage_targets)}
            if len(directories) != 1 or not next(iter(directories), ""):
                raise Error("missing_workflow_directory", f"{binding.qid}: select a target with a workflow location",
                            qualified_id=binding.qid)
            binding.workflow_directory = directories.pop()
        path, qid = binding.path, binding.qid
        if producer is not None:
            if producer.transfer:
                producer.target = replace(target, scheduler="none")
            binding.producer_qid = producer.qid
            binding.producer_workdir = producer.target.directory
            if binding.location == "rundir":
                binding.producer_run_root = producer.target.run_root
            destination = (
                tuple(sorted(producer.target.ssh.items())),
                posixpath.normpath(
                    binding.final_path("<run>", producer.target.directory)
                ),
            )
            if destination in destinations or path in producer.outputs:
                raise Error(
                    "invalid_file", f"{qid}: multiple declarations write {path}",
                    qualified_id=qid,
                )
            destinations.add(destination)
            producer.outputs[path] = binding
        for reader in consumers:
            if path in reader.inputs:
                raise Error(
                    "invalid_file",
                    f"{qid}: duplicate input path {path} for {reader.qid}",
                    qualified_id=qid,
                )
            if (
                not reader.transfer
                and target is not None
                and reader.target.ssh != target.ssh
            ):
                raise Error(
                    "invalid_file",
                    f"{qid}: connect a Transfer to copy the file between execution hosts",
                    qualified_id=qid,
                )
            if producer is not None:
                parents[reader.key].add(producer_key)
            reader.inputs[path] = binding
    for stage in stages.values():
        if stage.transfer and (len(stage.inputs) != 1 or len(stage.outputs) != 1):
            raise Error(
                "invalid_file",
                f"{stage.qid}: Transfer requires one source file and one destination file",
                qualified_id=stage.qid,
            )
    return parents


def check_run_policy(choices, qid):
    if choices["run_policy"]["value"] not in {"always", "if_missing"}:
        raise Error(
            "invalid_configuration", f"{qid}: run_policy must be always or if_missing"
        )


def script_target(target, choices, hosts, qid):
    host = hosts.get(choices["host"]["value"])
    script = choices["script"]["value"]
    if host is None:
        raise Error(
            "invalid_configuration", f"{qid}: choose a configured execution host", qualified_id=qid
        )
    if not script.endswith(".py") or any(
        not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.-]*", part) for part in script.split("/")
    ):
        raise Error(
            "invalid_configuration",
            f"{qid}: choose a relative Python script under the configured directory",
            qualified_id=qid,
        )
    script = str(PurePosixPath(target.script_directory) / script)
    try:
        arguments = json.loads(choices["arguments"]["value"])
    except ValueError:
        arguments = None
    if not isinstance(arguments, list) or any(
        not isinstance(value, str) or "\0" in value for value in arguments
    ):
        raise Error(
            "invalid_configuration",
            f"{qid}: arguments must be a JSON array of strings without NUL",
            qualified_id=qid,
        )
    if "{parameters_file}" in arguments and not target.parameter_file:
        raise Error(
            "invalid_configuration", f"{qid}: no generated parameter file is configured", qualified_id=qid
        )
    return replace(
        target, directory=host.workdir, launcher=host.launcher, scheduler=host.scheduler,
        ssh=host.ssh, workflow_directory=host.workflowdir, run_directory=host.rundir,
        parameter_directory=host.parameter_directory, slurm=host.slurm,
        visualizer_root=host.visualizer_root, host_name=host.name, script_path=script,
        argv=[script, *arguments],
    )


def plan(network, config, registry, discover_child):
    from parameter_files import bind_configuration, validate_selections
    from workflow_groups import flatten_workflow

    network = deepcopy(network)
    check("network", network, "invalid_network")
    backend = network.get("backend", IDENTITY)
    if backend["id"] != IDENTITY["id"] or backend.get("plugin"):
        raise Error(
            "incompatible_backend", "The root graph requires an orchestrator registry"
        )
    if "registry_digest" in backend and backend["registry_digest"] != registry["__backend"]["registry_digest"]:
        raise Error("stale_registry", "The network was saved with a different registry")
    if "plugin" in network:
        raise Error(
            "invalid_network", "Plugin initialization belongs to a CORAL child workflow"
        )
    occupied = set()
    identify(network, "", occupied)
    workflow = flatten_workflow(network["workflow"], registry)
    configuration_bindings, execution_edges, workflow_inputs = bind_configuration(workflow, registry)
    execution_workflow = {**workflow, "edges": execution_edges}
    dependencies(execution_workflow)
    validate_port_limits(execution_workflow, registry)
    stages = {}
    native_registries = {}
    for key, node in workflow["nodes"].items():
        qid = node["qualified_id"]
        if node["type"] in FILE_TYPES or node["type"] in VALUE_TYPES:
            continue
        if node["type"] == TRANSFER_TYPE:
            if (
                node.get("node_type", "void_function") != "void_function"
                or "value" in node
                or "parameter_bindings" in node
            ):
                raise Error(
                    "invalid_network", f"{qid}: set Transfer options in configuration"
                )
            choices = merge_choices(
                registry[TRANSFER_TYPE]["configuration"],
                node.get("configuration", {}),
                qid,
            )
            check_run_policy(choices, qid)
            stages[key] = Stage(
                key,
                qid,
                local_file_target(config),
                node,
                choices,
                (False, 1, 1, "", ""),
            )
            continue
        target = config.targets.get(node["type"])
        if target is None or node["type"] not in registry:
            raise Error("unknown_node", f"{qid}: unavailable node {node['type']!r}", qualified_id=qid)
        if node.get("node_type", target.node_type) != target.node_type:
            raise Error(
                "invalid_network", f"{qid}: expected node_type {target.node_type}"
            )
        if "parameter_bindings" in node or (not target.plugin and "value" in node):
            raise Error(
                "invalid_network",
                f"{qid}: executable parameters belong in configuration.parameters",
            )
        for field in ("arguments", "inputs", "outputs"):
            expected = registry[node["type"]][field]
            actual = node.get(field, expected)
            if field == "arguments":
                expected, actual = [
                    [{key: value for key, value in arg.items() if key != "max_connections"} for arg in args]
                    for args in (expected, actual)
                ]
            if actual != expected:
                raise Error(
                    "invalid_network",
                    f"{qid}: {field} disagrees with the target registry",
                )
        choices = merge_choices(
            registry[node["type"]]["configuration"],
            configuration_bindings.get(key, node.get("configuration", {})),
            qid,
        )
        validate_selections(registry[node["type"]]["configuration"], choices, qid)
        if target.script_directory:
            target = script_target(target, choices, config.hosts, qid)
        settings = (False, 1, 1, "", "") if target.parameter_generator else resources(target, choices, qid)
        check_run_policy(choices, qid)
        if target.plugin:
            if node.get("node_type") != "network":
                raise Error(
                    "invalid_network", f"{qid}: a CORAL node requires node_type network"
                )
            child = node["value"]
            backend = child.get("backend", {"id": "coral"})
            if backend["id"] != "coral" or (
                target.plugin_id
                and backend.get("plugin", target.plugin_id) != target.plugin_id
            ):
                raise Error(
                    "incompatible_backend",
                    f"{qid}: child requires a different CORAL plugin",
                )
            child_registry = registry[node["type"]]["value"]["registry"]
            if child.get("plugin"):
                child_registry = discover_child(target, child["plugin"])
            native_graph(child, child_registry)
            native_registries[key] = child_registry
        stages[key] = Stage(
            key, qid, target, node, choices, settings,
            workflow_inputs=workflow_inputs.get(key, {}),
        )
    parents = bind_files(
        execution_workflow, stages, registry, config, configuration_bindings
    )
    return network, stages, parents, native_registries, occupied


def parameter_text(parameters, name):
    parameters = clean_parameters(parameters)
    if name.endswith(".json"):
        return encode(parameters)

    def lines(tree, indent):
        for key, item in tree.items():
            if any(char in key for char in "\r\n#="):
                raise Error("invalid_parameters", f"Invalid PRM entry name {key!r}")
            if isinstance(item.get("value"), str):
                value = item["value"]
                if any(char in value for char in "\r\n#"):
                    raise Error("invalid_parameters", f"Invalid PRM value for {key!r}")
                yield f"{indent}set {key} = {value}"
            else:
                yield f"{indent}subsection {key}"
                yield from lines(item, indent + "  ")
                yield f"{indent}end"

    return "\n".join(lines(parameters, "")) + "\n"
