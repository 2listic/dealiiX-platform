# Python orchestrator

The orchestrator runs CORAL workflows and standalone programs as nodes in one
workflow. Configure each installation or program as a separate target to use
multiple CORAL plugins or machines. The same graph can mix local processes,
direct SSH and Slurm.

## Configuration and documents

The CLI validates the full registry and saved graph, parameter trees and
effective CORAL graphs using the schema identifiers in `schemas/`.
The [saved workflow](../../schemas/workflow-v1.schema.json) is the editor input. The [native network schema](../../schemas/network.schema.json) documents CORAL adapter files. The identities are `__backend` in a registry and `backend` in
a graph, with a logical `id` and optional `plugin`. The CLI checks an explicit
identity against the selected target when the target declares a plugin ID.

The reference backend implements the configuration example in
[#265](https://github.com/2listic/dealiiX-platform/issues/265). The registry carries
node defaults in `configuration` and each CORAL node's child registry in
`value.registry`. The Python profile specifies the implementations and launch
settings.
Discovery publishes named inputs and outputs. The adapter resolves native CORAL argument positions.
The root registry lists callable requests in `operations`. A node publishes its editable `configuration` template and its child registry in `value.registry` when applicable. Set `configuration_exposable` to allow configuration ports.
A placed CORAL node stores the child **graph** in `value`.
Placed nodes can set `configuration` using the same deal.II parameter leaf format
and override only the fields they need. Installation paths, SSH settings and the
scheduler reside in the root configuration. An executable's own parameter
document is saved in its instance's `configuration.parameters`.

An instance that permits exposure can connect scalar configuration ports.
The orchestrator copies the value into the effective target parameters before
launch. These connections do not introduce run-time scheduling dependencies.
An unconnected exposure uses the instance's own value.

**Selection** supplies a value from a finite set. Drag an exposed selection input
onto the canvas to create a connected literal with the same choices. The
workflow instance stores the array in `choices` and the selected string in
`value`. Preflight and submission check that every offered choice is accepted
by the input, even when the current value is accepted by both ports.

The root palette provides **Option** (`bool`), `int`, `double` and
`std::string`. Set `configuration.value` as the local input and expose it
when it should receive a connection. A connected value takes precedence.
The node evaluates `configuration.output_value` before scheduling and sends
its typed result through its existing output. The expression defaults to
`{value}`. For example, `{input_node1.config.filename}_{value}.pvd` reads
`filename` from the configuration of the directly connected producer. The
lookup also accepts executable parameters such as `config.parameters.filename`.
Booleans allow `|` and scalar `==`, as in
`{value} | {input_node1.config.filename} == "ciao"`. Expressions cannot read
an unconnected node or the runtime output of a solver. A workflow with the
older instance `value` still uses it as the local input.

**Read JSON field** takes one File input and has variants for double, int,
bool, string and selection. Its gear exposes a JSON Pointer, such as
`/result` or `/results/0/value`. An empty pointer reads the whole document.
For selection, provide the allowed strings in `options` as a JSON array.
Connect **Result** to the exposed input of a compatible primitive. The
reader waits for the file and reports its typed result during the run.
For example, the receiving double can use `output_value = {value}`.

Use the example profile as a template for new targets. Set `node_id` in each
executable to publish a stable scoped identifier such as
`orchestrator::immersx::coral`.
The default palette section is **Orchestrator**, with the ID's short name as
the tile label. Set `display_name` to label a target, `class_name` to publish
it under a class, or `palette_section` to choose a section explicitly. A profile
can contain direct local and SSH targets together. Tiles are grouped by host
within the section or class. Set `palette_subsection` to override the group.
An optional host `display_name` labels its palette subsection. An empty value
uses the name of the host section, which also identifies the host in settings.

| Setting                                | Meaning                                                                                                                                                                                             |
| -------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `runs_directory`                       | Absolute local directory for orchestration records.                                                                                                                                                 |
| `target`, `binary`                     | Name of a host section and absolute program path on that host. |
| `node_id` | Stable registry identifier relative to `orchestrator::`. |
| `display_name`, `palette_section`, `class_name`, `overload_group`, `variant_name` | Registry labels for concrete entries, sections, classes and overload families. |
| `plugin`, `plugin_id`                  | CORAL plugin path and optional logical identity. Omit both for a standalone executable.                                                                                                             |
| `mpi_enabled`, `mpi_processes`         | Defaults for the stage's MPI switch and rank count. A placed node can override them. |
| `dependency_ports` | Enables explicit ordering-only ports. Standalone executables omit them by default. |
| `allow_exclusive` | Enables exclusive execution for the stage. |
| `parameter_template`, `parameter_file` | Optional template and generated filename (`.json` or `.prm`). A template without a filename uses `parameters.json`. |
| `inputs`, `outputs` | Typed ports published by a standalone executable. Omit either section or use an empty object to publish no ports on that side. |
| `argv` | Ordered program arguments. Use a JSON array or numbered parameter leaves. |
| `config` | Defaults for nested values edited through the node's gear. |
| `environment` | Named environment values for the executable and its MPI launcher. |

### Executable inputs, outputs and arguments

Add the following fields to a target under `configuration.Executables` in the
JSON backend profile. Supply the usual `target`, `binary` and `node_id` alongside them.

```json
{
  "inputs": {
    "filename": { "type": "file" },
    "number_of_cycles": { "type": "int" }
  },
  "outputs": {
    "filename": { "type": "file", "path": "solution.vtk" },
    "result": { "type": "double", "from": { "stdout_json": "/result" } }
  },
  "config": { "solver": { "mode": "default" } },
  "argv": [
    "--parameter", "{inputs.filename}",
    "--output", "{outputs.filename}",
    "--n-cycles", "{inputs.number_of_cycles}",
    "--mode", "{config.solver.mode}"
  ]
}
```

- Port IDs use letters, digits and underscores and start with a letter or
  underscore. Types are `file`, `int`, `double`, `bool`, `string` and
  `selection`. A `selection` port declares a nonempty `choices` array.
- Connect every declared input. File ports connect through a File node.
  For a produced file, its File node uses the path declared on the output.
  Declared outputs are checked and recorded even without a consumer.
- `{inputs.name}` resolves to the connected scalar value or file path.
  `{outputs.name}` resolves to the path of a declared file output in the
  stage directory. `{config.section.name}` reads the node configuration.
  Each element contributes one argument, including when a value contains
  spaces. The backend reports invalid references during validation.
- Scalar outputs are extracted after a successful exit. `stdout_json`
  is a JSON Pointer into the JSON document written to stdout. With this mode,
  progress and diagnostics can go to stderr. To read a declared output file,
  use `"from": { "file": "report", "json_pointer": "/result" }`.
  The backend checks the type and reports results by port ID in
  `port_values`. Connected stages wait for those values before launch.
- A portless executable can run with no arguments, or with fixed or
  configuration-derived arguments. With an explicit `parameter_file`,
  omitting `argv` passes that filename. Use `{parameters_file}` and
  `{run_directory}` as whole arguments for the generated parameter path and
  stage directory. An empty `argv` passes no arguments.
- Existing profiles that still use aggregate File ports may explicitly
  enable `legacy_file_ports` while migrating to declarations. New targets
  start with no implicit file ports.

### Delegated CORAL workflows

Register the CORAL executable and plugin as a generic target. Declare file
paths at the placed workflow instance through `file_inputs` and
`file_outputs`. An empty or omitted list adds no ports. Expose parameter
values and scalar inputs from the child workflow through the editor's
configuration exposure mechanism. The same registry entry can open graphs
with different interfaces.

Use an object such as `{"id": "mesh"}` in either file list to take the path
from a connected File node. Use `{output:mesh}` in the producer and
`{input:mesh}` in the consumer. Change the File node's `path` to rename the
artifact without editing either stage. A File node can also expose its
`path` as a string to a configuration input. With both file roles disabled,
it supplies text and creates no file dependency.

### Parameter files as workflow outputs

The backend's `Parameters` section publishes configurable generators. Its
default entry, **Parameters**, starts with an empty parameter tree.

1. Optionally connect a File to **Template**. The connected file takes
   precedence over the registry entry's optional absolute `template` path.
   A template produced upstream becomes available when its producer succeeds.
2. Open the generator's gear and edit the parameter tree. Saving records
   explicit overrides. Other fields inherit their values from the template
   on each execution. The backend reads PRM, JSON and YAML templates.
3. Connect **Parameter file** to a File. Set its relative `path` and
   `location` in the File's gear. For example, `solver.prm` and `rundir`
   produce a separate PRM for each run. Its extension selects the writer.
   Enable both file roles to connect consumers to the same File.
4. To publish at a fixed path, select `workdir` (or `workflowdir` for the
   workflow collection). An existing destination makes publication fail by
   default. Enable `overwrite` on this File to replace an existing regular
   file after successful generation. Each run keeps its own copy.

With no output connection, the generator writes the registry's `filename`
in its run directory. The default name is `parameters` plus the configured
template's extension, or `parameters.json`. Plain JSON and YAML templates
supply native value types. JSON output from an empty tree uses the deal.II
parameter-tree representation. An entry's `target` selects its execution
host. Use named auxiliary input ports to bind file references such as
`{input:mesh}` inside a template.

Set `script_directory` to an absolute directory of Python scripts and use the
Python interpreter as `binary` to publish a reusable script node. Each instance
selects a configured host, a relative `.py` path and a JSON array of argument
strings. Omit fixed `argv` for this target.

## Declared files

The palette includes **LocalFile** and **RemoteFile**. Add one to the root
workflow and edit `path`, `input_file`, `output_file`, `optional`, `location`
and `target`. Use a relative path such as `mesh/mesh.msh`. Connect a stage's
**Output files** port to the file's **Produced by** port. Connect the file's
**Read by** port to the matching **Input file** port. Each numbered port
accepts one file. The backend derives the order from the first occurrence
of each `{input:...}` or `{input_dir:...}` reference in the configured
argument list. A saved stage may specify its ordered `file_inputs` list
for an instance-configured Python script or for files consumed through a
solver deck. It must keep referenced files in argument order. Use endpoint
IDs such as `input-file-1` in edges and group bindings. The backend checks
that each port receives the file listed at its position.

A file can have one producer and several consumers. Enable both file roles
for an intermediate file.

File configuration fields can be exposed as inputs and outputs. The
orchestrator resolves their connections before assigning files to stages.
An exposed `path` provides the configured relative path as a string.

The `target` option selects a configured working directory and, for
**RemoteFile**, its SSH connection. `auto` uses the producing stage or an
unambiguous consuming stage or target. A **LocalFile** with no suitable
local stage or unique local target uses the `files` subdirectory of the
orchestrator's `runs_directory`. If multiple remote targets are plausible,
select one explicitly.

- `workdir` is permanent. An external input resolves relative to its selected
  or inferred working directory. A produced file is written inside the stage's
  run directory first, then published in the producer's working directory
  after the stage and its output checks succeed. Set `overwrite=true` to replace
  an existing regular file. Its default is `false`.
- `rundir` is specific to the run. A producer is required, and all consumers
  use the file in that producer's run directory.
- `workflowdir` uses the collection configured on the execution host.
  Published outputs use the same overwrite setting as `workdir`.
- `auto` chooses `rundir` for a Parameters output and `workdir` otherwise.

## Contract review

The profile in [examples/immersx.config.json](examples/immersx.config.json)
publishes ImmersX as a scoped CORAL node. Local and remote variants can opt
into the same overload family when their declared interfaces are compatible.
Child registries remain scoped to the concrete variant.

Questions for the next protocol revision include the stability of native
CORAL signature keys between builds, typed capabilities for parameter widgets,
and named file ports. The current prototype uses deal.II parameter patterns,
port positions and explicit File nodes in a saved workflow. Status is polled
by run ID. CORAL subnetworks own their implementation graph and artifact paths
are interpreted by the backend.

### Hosts and Executables

A structured profile groups installation settings under `Hosts` and
`Executables`. Each executable's `target` names a host section. A host sets
`address` (empty for local execution), optional `ssh` options, `workdir`,
`rundir`, and optional `workflowdir` and `visualizer_root`. Absolute paths
are interpreted on that host. `workdir` holds permanent inputs and
published outputs. `rundir` holds
each stage's files under `<run_id>/<qualified_id>`. `runs_directory` still
selects the orchestrator's local records directory, separate from the stage
directories. `workflowdir` controls the corresponding stage placeholder.
`visualizer_root` maps the host's mount of the frontend's configured
visualizer data directory. The service reports a relative viewing path for
artifacts inside that subtree.

Host-level execution settings:

| Setting | Meaning |
| --- | --- |
| `scheduler` | `none` for direct execution or `slurm` for batch jobs. |
| `mpi.launcher` | Command or absolute path. Defaults to `mpirun` for direct hosts and `srun` for Slurm. Validation checks the launcher on that host when a stage enables MPI. |
| `mpi.coral_mode` | `backend` (default) starts MPI around CORAL. `application` lets CORAL run once and delegates MPI to its application. |
| `slurm.nodes`, `slurm.partition`, `slurm.time_limit` | Host allocation defaults. The requested node count is capped by the available ranks. Serial stages request one node. |

Keep each executable's `node_id` stable when renaming its section. An explicit
`file_target_id` can give File nodes a different stable target name.
Use separate host sections for direct and Slurm execution on the same
machine. They can share SSH settings and directories.

If a profile declares no explicit collections, each host with a `workflowdir`
exposes one read-only collection.
