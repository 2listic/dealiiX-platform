# Workflow contract v1

The contract defines the documents and messages exchanged by a workflow editor
and a backend. The backend owns execution, including target selection,
placement, scheduling, MPI, caching, recovery and file storage. The backend may
declare execution controls such as exclusivity, run policy and MPI ranks as
optional parameters in a stage's configuration schema. The editor handles
those controls like any other declared parameter.

Saved workflows, execution requests, replies and registry progress messages carry the JSON number `1` in `version`. Backend and plugin versions in identity records are implementation-defined strings.

## Discovery

### Operations and configuration

`describe` identifies the service, operations, registry scopes and current
registry revision. Every service publishes `configuration_digest`. Services
that advertise `configure` publish an editable root parameter tree and its
current digest. A successful `configure` matches the supplied digest, saves
the new tree and returns updated discovery data. The backend owns persistence.
With no `configure`, the digest is the empty string and the root settings control
is unavailable. Clients pass the returned digest unchanged. Node configuration
is declared separately and saved with each workflow instance.

Discovery may advertise additional operation names. A v1 client calls only operations it implements.

The registry digest identifies the registry independently of the configuration.

### Launching the backend

The first subprocess discovery uses `backend exchange` with no configuration
option. A configurable service may advertise `configuration_file: true` in
`__backend`. A client with a selected file can then discover and use that
installation through `backend --configuration CONFIG_FILE exchange`. Without
that declaration the client uses `backend exchange` for all operations.

### Unavailable targets

When some configured targets cannot be discovered, the service may return
the available nodes and an `__backend.unavailable_targets` object mapping
each omitted type ID to a diagnostic. Clients can display these diagnostics
alongside the available palette.

### Type IDs and ports

Each registry publishes stable,
case-sensitive type IDs within its scope, including a distinct ID for each
overload. Labels and C++ signatures are presentation metadata. Each definition declares its ports and may supply a configuration template or a child registry.
A node definition reserves `extensions` for optional, namespaced metadata. Unknown top-level fields on a node definition are invalid.

Discovery publishes `inputs` and `outputs` as objects keyed by stable port ID. Each entry describes its label (`name`), data type and connection limit. An output may name its corresponding `passthrough_input` for display. Native argument arrays, indices, and implicit return values are private to the adapter.
A port `type` is an opaque type ID: the contract gives meaning only to `selection`, and clients compare types as [Type matching](#type-matching) describes.

### Selection ports

A port with `type: "selection"` declares a nonempty array of unique string `choices`. A registry scope that offers selection inputs declares a selection source for the editor. Dragging a selection input onto the canvas creates and connects a registered `selection_source: true` literal in the same scope. The instance copies the destination choices and starts with a member as its editable `value`. Such a definition has one selection output and no inputs. The workflow saves the instance's `choices` and `value`; editing the value preserves the domain. Ordinary selection outputs publish their fixed domain directly on the port. A selection input accepts only a selection output whose **entire offered domain is a subset** of its accepted domain. Order does not affect compatibility. Both preflight and submission check this rule using the actual endpoints, including across transparent groups. For example, an output offering `["CG","LU"]` cannot feed an input accepting `["CG","GMRES"]`, even when `value` is `"CG"`.

### Connection limits and groups

The per-port `max_connections` is a positive integer or `null` for unlimited.
When omitted, it defaults to one for an input and unlimited for an output.
Each direction of a pass-through has its own ID, label, cardinality and runtime metadata.
A group binds to a child endpoint by logical node ID, direction and port ID.
Multiple ports may have identical labels. Count connections at the underlying endpoint across group boundaries.
A producer with `max_connections: 2` and one internal consumer can expose one
additional connection. Each enclosing group's internal consumers reduce the
remaining capacity available to its parent.
Both validate and submit reject a missing minimum connection or a `run_when` on a node that does not advertise it.
A virtual parameter input accepts one connection. A virtual parameter output
can feed any number of inputs. A list-valued input receives one list per
connection. To assemble independent values into one ordered list, use a stage
which declares how its inputs are ordered.

### Type matching

Public type IDs match exactly by default. A backend can publish accepted base types on its outputs.
A scope that advertises `__backend.type_matching: "coral-cpp"` also matches native C++ types that differ only in spelling: whitespace, `const`, the ABI namespaces `__cxx11::` and `__1::`, `std::basic_string<char, …>` read as `std::string`, and `, std::monostate` in a template argument list. `coral-cpp` converts no values: an `int` output does not feed an `unsigned int` or `double` input.
A definition's optional `scalar` selects its literal editor independently of its type ID.

### Parameter editors

A parameter leaf can describe its editor in JSON, for example
`"editor": {"kind":"integer","minimum":1,"maximum":32,"port_type":"mesh-count"}`.
The controls are `text`, `boolean`, `integer`, `number` and `selection` (with ordered `choices`).
Unknown kinds use a text editor and preserve the original string.
An explicit descriptor takes precedence over native pattern hints. The backend validates submitted values.

### Gear and capabilities

The editor offers a gear when the definition supplies instance port families or a `configuration` template and opens a delegated workflow using its embedded registry. The optional boolean capabilities default to false. `configuration_exposable` allows configuration ports, `workflow_inputs` forwards child inputs, `supports_run_when` offers a stage execution condition, and `hidden` hides the type from the palette. Service requests are listed only in `__backend.operations`.

A backend offers only the authoring features its definitions declare, and a client offers each one only where it is declared. The following are optional: a `dynamic_ports` family with `binding: "name"` (saved as `instance_ports`), the `path` and `alias` File bindings (saved as `file_inputs` and `file_outputs`), a registry-declared `parameter_resource`, the `parameter_file` generator, and the `resolve_files`, `read_parameters` and `write_parameters` operations. Validation rejects a saved `instance_ports` on a node whose definition declares no `name` family.

### Connected File previews

The optional `resolve_files` operation previews authoring state without requiring a
runnable graph. Send `target_type`, the current `configuration_digest` and
`connections`. Both `inputs` and `outputs` map the owning stage's stable port IDs
to lists of connected peers; an empty list means disconnected. Follow transparent
group bindings. Pass each peer's `type` and opaque configuration tree. Set
`bound` when its configuration can be supplied by an enclosing graph. Include
the stage's instance `file_inputs` and `file_outputs` if present.

For a Parameters generator the service returns a human-readable `destination`.
A connected template yields either `template.parameters` (inherited values)
or `template.notice` (an explanation, e.g. a pending producer). A disconnected
template uses registry defaults. The destination label is display text.

For a delegated node, `file_references.file_type` identifies the participating
ports. The service returns `choices` (objects with `token` and `label`) and
`valid` (all accepted token strings, including aliases). The editor inserts
the selected token verbatim. The registry's `inputs`, `outputs` and optional
`input_directory` templates delimit references the editor can check against
`valid`. The backend owns target selection, path resolution and substitution.
When this operation is unavailable the desktop supports ordinary string editing
and explicit parameter overrides.

A primitive may declare a typed `configuration.value` and a string
`configuration.output_value`. An exposed `value` input takes precedence
over the local value when connected. The backend evaluates the expression
before scheduling and returns the input and result as typed JSON scalars
in the node's `input_value` and `output_value` status fields. Clients leave
connected input fields blank until their backend reports a value for the
current workflow. Expression references are restricted to the effective
input and the effective configuration of the node connected to it.

A backend may offer `read_parameters` and `write_parameters`. The client sends an opaque `resource_id`, the owning `target_type` and the configuration revision. Reading returns a JSON [parameter tree](parameters.schema.json) and an opaque revision. Writing sends the edited tree and its expected revision. A stale write fails and leaves the current resource intact. A node definition may declare `parameter_resource: {target_type, resource_id}`. Pass both fields verbatim; the visible node and the resource owner can have different types. For a saved literal explicitly marked with `parameter_bindings`, its value is the resource ID and the nearest enclosing delegated stage is its owner. Transparent groups preserve that ownership. Clients use the same node configuration entry point for inline values and declared resources. A filename extension carries no editing semantics.

A registry node can advertise `parameter_file` with `template_port` and `output_port` (stable ordinary File port IDs), `default_filename` and `defaults` (a parameter tree). The optional template input accepts zero or one connection. Port declarations may specify `min_connections` and `max_connections`. An omitted minimum permits an unconnected port.

The gear displays inherited values and stores explicit instance overrides under `configuration.parameters`. A connected template takes precedence over registry defaults. A template produced upstream is read after its producer succeeds. The backend merges the overrides, resolves bound file references and serializes the result. The frontend edits the same JSON tree for every supported format.

A connected output File owns its destination. Its path, location and publication settings are edited once, on that File. The generator gear displays the destination read-only. Without an output connection the generator materializes its default filename in its run directory. The backend exposes the destination's location and overwrite policy in the File's ordinary configuration. For a persistent destination the default preserves an existing file and reports a publication failure. Explicit overwrite permits atomic replacement of a regular file. Downstream stages consume the version produced by their own run.

## Saved workflow

The [saved workflow schema](workflow-v1.schema.json) describes the canonical
graph. Each graph refers to a registry scope. Persist the public signatures
of the types used in that scope so the editor can display the graph offline.
Each endpoint names a stable port ID within its direction. The adapter maps
IDs to native indices. An added optional port or a reordered definition
leaves graphs using compatible ports executable.

### Optional ports on a placed node

Publish `dynamic_ports.inputs`, `dynamic_ports.outputs`, or both to offer
editable ports in the gear of a registered or delegated node. Each family
declares the wire `type`, display `label` and `binding`. The two directions
are independent. Optional `actions` lists the gear operations (`add`, `remove`,
`reorder`), with all three allowed by default. A selection family supplies
`choices`. Each family may specify minimum and maximum connections per port.
Other static ports remain available. A family may list
static endpoint IDs in `replace` to replace an aggregate when individual
ports are present.

| Binding | Saved instance field                  | Meaning                                        |
| ------- | ------------------------------------- | ---------------------------------------------- |
| `name`  | `instance_ports.inputs` or `.outputs` | Named ports of the declared wire type          |
| `path`  | `file_inputs` or `file_outputs`       | Ordered relative paths checked by the adapter  |
| `alias` | `file_inputs` or `file_outputs`       | Named file roles bound to connected File nodes |

For example, `"dynamic_ports": {"inputs": {"type": "double", "label": "Measurement", "binding": "name"}}`
offers numeric inputs. A placed node saves
`"instance_ports": {"inputs": [{"port_id": "sensor-a", "name": "Inlet pressure", "type": "double"}]}`.
Edges and group bindings refer to `sensor-a`. Order and display name can change
independently. The saved type is checked against discovery before execution.

File entries use `{"port_id":"arterial-trace","path":"arteries.csv"}` or
`{"port_id":"volume","id":"mesh"}`. Older string paths and objects containing
only `id` have positional IDs such as `input-file-1`. The editor records
explicit IDs when modifying these lists. Discovery may publish required file
entries as defaults. The backend interprets their binding to executable
arguments. Optional families and defaults are also included in saved
signatures so a client can open a workflow offline.

Instance parameter exposures identify a source and parameter path. A group
binds its external ports to immediate child endpoints. A delegated stage
declares the registry scope of its embedded workflow.

A backend that supports sharing an unlimited output can resolve an external
group binding to a child output already used inside the group. Apply any
declared connection limit to the resolved endpoint across group boundaries.

Save effective static parameter values, explicit seeds and declared runtime
bindings. Values may be elementary values, strings, lists or dictionaries.
The consumer interprets the value against its declared type and constraints.
Each node has a sibling-unique identity: its explicit `id` or its graph key.
Edges use that identity. Paths are arrays of identities from the root, for
example `["2", "pressure_out"]`. Status, diagnostics and artifact lookups
resolve those paths within the immutable run snapshot.

The extension object carries optional application metadata.
A workflow lists execution dependencies in `required_features`. Discovery
publishes the supported feature IDs in `__backend.features`. An
unsupported requirement prevents submission and is reported to the client.
An extension payload without a required feature must be safe to ignore
during execution. Backend-specific target IDs, when carried by a stage,
are opaque to the editor.

The [schema index](README.md) identifies which wire formats the reference
implementations currently exercise. Update schema, clients and fixtures
together during pre-freeze development.

### Conditional execution

A registry definition can advertise `supports_run_when: true` for a registered
or delegated stage with a configuration template. The stage gear offers
**Only run when**. Enabling it selects one configuration leaf by its path
and a string to compare for equality. The editor offers the accepted values
for a selection and `true` or `false` for a boolean. Free-text fields use the
literal text entered. The editor also allows an existing condition to be
edited or removed after import.

Save writes the condition on the **stage instance**. For example, the
pilot check stores `"run_when": {"path":["parameters","runselection"],"equals":"pilot"}`.
Path elements are the exact configuration keys, including spaces or punctuation.
Turning the control off and saving removes `run_when`. Its absence makes the
stage eligible in either simulation mode. The choice of `run_policy` is independent.

At planning time the backend resolves connected configuration values and
compares the effective leaf to `equals` using exact string equality. A mismatch
excludes the stage and consumers that depend on it, including through file
edges and transparent group boundaries. Independent stages remain eligible.
The saved workflow stays intact. The backend applies output reuse
(`run_policy: "if_missing"`) to eligible stages.

### Elementary values

An elementary node can expose one input at the configuration path
`["value"]`. The port accepts the type advertised by that node, including
native elementary types such as `std::vector<double>`. The configuration leaf
is the default when the input is unconnected. The ordinary output retains its
registered type. The editor enables this exposure when creating an elementary
node and keeps the exposure on the saved node instance.

An output marked `runtime_value` becomes available when its stage succeeds.
A primitive connected to it is scheduled after that value has been produced. Preflight leaves those values unresolved. Run status reports
the result in `output_value` and the connected primitive's input in
`input_value`.

## Validate and submit

A subprocess `exchange` reads one JSON request from stdin and writes one JSON
reply to stdout. Application failures have structured diagnostic replies.
Startup and transport failures without a usable reply exit nonzero.

`validate` checks the graph without starting an execution. The editor may
check connections before sending the graph. The backend remains authoritative
for scope, endpoint existence, direction, type compatibility, connection
limits and cycles at every depth, including delegated graphs. A successful
preflight guarantees the existence, direction, declared type compatibility
and cardinality of every connection. Solver operations and checks that
require their execution happen during the run. A failed check returns a
code and a message, with the node path when available.
A service that offers partial execution returns a `partial_execution_available` diagnostic
from `validate` or `submit` before starting work. Its message explains the limitation.
`partial.unavailable` lists the snapshot paths of all nodes that cannot run, including
dependents. The frontend shows the warning and offers **Proceed** or **Abort**.
Abort ends the interaction locally. Proceed submits the same graph with
`accept_partial` set to the opaque `partial.token`. The token binds consent to the
graph, revisions and unavailable set. A changed offer requires fresh consent.
Services reject unrecognized tokens before starting work. On acceptance the backend
runs feasible work and reports an attributable terminal outcome for each excluded node.

`submit` accepts a saved workflow against the declared configuration and
registry revisions, and returns a run ID. The backend retains the snapshot
used by that run. A stale configuration yields a conflict. For a refreshed registry, check the
used types and connections against their saved signatures. A client-supplied
`request_key` returns the original run ID for a retry of the same
request and reports a conflict if its key is reused for different inputs.
Keys are scoped to the service run store and survive a service restart for
the lifetime of the retained run. Persist the key locally before sending. On
an interrupted exchange, reopening the same workflow and submitting the same
request recovers the accepted run. After an acknowledgement, a new submission
gets a new key.

## Observe and control

Discovery-only services implement `describe`. Execution services also
provide `validate`, `submit` and `status` by run ID. Services advertise optional requests such as `configure`, `cancel` and `replay` individually.
Run history and long polling are tracked in [#244](https://github.com/2listic/dealiiX-platform/issues/244). A client saves,
opens, validates and submits the same canonical workflow document.

Use the run ID for status, logs, controls and outputs. A status snapshot
has an integer `revision` scoped to its run ID. A change to observable state
advances the revision, including changes to nodes, diagnostics and scheduling.
Apply a snapshot only if it is newer than the one displayed. Once a run is
terminal its phase is final. In a canonical run, match nodes and diagnostics
to the canvas using the exact `node_path` array. The keys of listing maps are
opaque. A failed state
includes an attributable diagnostic when available. Run phase distinguishes
queued, active and terminal outcomes. A terminal snapshot is stable.
A transport failure leaves the last known state in place.

| Node observation                 | Wire representation                                  |
| -------------------------------- | ---------------------------------------------------- |
| Condition evaluated false        | `state: skipped`, `outcome: condition_false`         |
| Required branch skipped          | `state: skipped`, `outcome: dependency_skipped`      |
| Excluded by accepted preflight   | `outcome: excluded`                                  |
| Dependency failed                | `outcome: blocked`, with the cause in the diagnostic |
| Producer could not supply a file | `outcome: not_produced`                              |
| Cached results verified          | `state: succeeded`, `reused: true`                   |

Discovery advertises optional controls and their input requirements.
`cancel` requests cancellation of a run. Its acknowledgement is distinct
from observing a terminal `cancelled` state. `pause` and `resume` keep the
run ID. A cancellation request takes precedence over concurrent pause or resume requests. Subsequent controls preserve a terminal outcome. An authorized client can reconnect to
an existing run regardless of which client submitted it.

`replay`, when offered, creates a new run from the recorded graph, static
inputs and runtime binding rules. If the backend cannot recover equivalent
inputs or execution context, it reports replay unavailable. Replayed
producers supply their new outputs to consumers. Random choices can yield
different outputs when the saved inputs leave them unconstrained.

## Results and editing

A reported output identifies its run, producing node and artifact. The
backend resolves the reference. The frontend can choose an available viewer
from the declared format. The backend reports unavailable results and known
changes to historical contents. A known mismatch may be shown as a warning
while the file remains accessible. For a canonical run, output and log listings map record keys to snapshot paths
in `node_paths`. A `logs` request optionally passes a byte `limit` (4–65536,
default 65536). Each reply returns a bounded page and `next_cursor`. Pass
the opaque cursor unchanged with the same run ID for the following page.
A null cursor means the reader reached the end of the currently available
logs. One producer's text may continue on the next page. An artifact read can address its producer by `node_path`.
A listing can include an opaque `artifact_revision`. Send it with the first
read to detect replacement between selection and download. Every `artifact`
reply includes its revision. Pass it back on every continuation with
`offset > 0`. A changed revision yields `artifact_changed`.
A result can include `viewer_url`, an absolute HTTP(S) GET URL for the dataset
in a viewer that can access all its members. Clients open the URL as supplied.
For a collection (for example PVD → PVTU → VTU), the viewer resolves relative
member references on its storage. Downloading the entry file returns that
single file. A `view_path` may alternatively address a desktop-configured
viewer sharing the backend's data directory.
Discard accumulated bytes and restart at offset zero to read the current version.

If the backend offers shared editing, a write addresses a document or
member and carries its expected revision. A competing write yields a
conflict and the editor keeps the unsaved draft. An in-place save uses the
original collection and workflow name and adopts the new revision from the
reply. The backend chooses the transport and publishes the file atomically.

| Resource              | Revision used by the client                                                                                   |
| --------------------- | ------------------------------------------------------------------------------------------------------------- |
| Service configuration | `configuration_digest` from discovery scopes configuration edits and resource requests.                       |
| Registry              | `registry_digest` identifies the observed definitions. Saved graphs additionally carry their used signatures. |
| Stored workflow       | `expected_revision` matches the revision from read or write. Use `null` to create.                            |
| Parameter tree        | `expected_revision` matches the resource revision returned by read or write.                                  |
| Artifact bytes        | `artifact_revision` from the first chunk protects all continuation reads.                                     |
| Run controls          | `scheduling.revision` orders reported scheduling changes. Cancellation takes precedence.                      |

## Acceptance

Exercise the same public request scenarios against the JavaScript mock and
Python backend. Run the local [mesh and scene example](https://github.com/2listic/dealiiX-platform/blob/experiment/python-reference-contract/tools/orchestrator/examples/mesh_scene/README.md)
through CORAL and Python. From the desktop, build a graph from declared
capabilities, reconnect to its run and open the dataset and scene. Verify a
real upstream-to-ImmersX handoff in the Virtual Human integration.
