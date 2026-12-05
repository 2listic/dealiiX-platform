# Workflow contract v1

The contract defines the documents and messages exchanged by a workflow editor
and a backend. The backend owns execution, including target selection,
placement, scheduling, MPI, caching, recovery and file storage. The backend may
declare execution controls such as exclusivity, run policy and MPI ranks as
optional parameters in a stage's configuration schema. The editor handles
those controls like any other declared parameter.

Saved workflows, execution requests, replies and registry progress messages carry the JSON number `1` in `version`. Backend and plugin versions in identity records are implementation-defined strings.

## Discovery

`describe` identifies the service, operations, registry scopes and current
registry revision. Every service publishes `configuration_digest`. Services
that advertise `configure` publish an editable root parameter tree and its
current digest. A successful `configure` matches the supplied digest, saves
the new tree and returns updated discovery data. The backend owns persistence.
With no `configure`, the digest is the empty string and the root settings control
is unavailable. Clients pass the returned digest unchanged. Node configuration
is declared separately and saved with each workflow instance.

The first subprocess discovery uses `backend exchange` with no configuration
option. A configurable service may advertise `configuration_file: true` in
`__backend`. A client with a selected file can then discover and use that
installation through `backend --configuration CONFIG_FILE exchange`. Without
that declaration the client uses `backend exchange` for all operations.
The registry digest identifies the registry independently of the configuration.

Each registry publishes stable,
case-sensitive type IDs within its scope, including a distinct ID for each
overload. Labels and C++ signatures are presentation metadata. Each definition declares its ports and may supply a configuration template or a child registry.

Discovery publishes `inputs` and `outputs` as objects keyed by stable port ID. Each entry describes its label (`name`), data type and connection limit. An output may name its corresponding `passthrough_input` for display. Native argument arrays, indices, and implicit return values are private to the adapter.

A port with `type: "selection"` declares a nonempty array of unique string `choices`. A registry scope that offers selection inputs declares a selection source for the editor. Dragging a selection input onto the canvas creates and connects a registered `selection_source: true` literal in the same scope. The instance copies the destination choices and starts with a member as its editable `value`. Such a definition has one selection output and no inputs. The workflow saves the instance's `choices` and `value`; editing the value preserves the domain. Ordinary selection outputs publish their fixed domain directly on the port. A selection input accepts only a selection output whose **entire offered domain is a subset** of its accepted domain. Order does not affect compatibility. Both preflight and submission check this rule using the actual endpoints, including across transparent groups. For example, an output offering `["CG","LU"]` cannot feed an input accepting `["CG","GMRES"]`, even when `value` is `"CG"`.
The per-port `max_connections` is a positive integer or `null` for unlimited.
When omitted, it defaults to one for an input and unlimited for an output.
A pass-through argument uses the same explicit limit in each direction,
counted independently.
A virtual parameter input accepts one connection. A virtual parameter output
can feed any number of inputs. A list-valued input receives one list per
connection. To assemble independent values into one ordered list, use a stage
which declares how its inputs are ordered.

The editor offers configuration when the definition supplies a `configuration` template and opens a delegated workflow using its embedded registry. Three optional boolean fields default to false. `configuration_exposable` allows configuration ports, `workflow_inputs` forwards child inputs, and `hidden` hides the type from the palette. Service requests are listed only in `__backend.operations`.

A backend may offer `read_parameters` and `write_parameters`. The client sends an opaque `resource_id`, the owning `target_type` and the configuration revision. Reading returns a JSON [parameter tree](parameters.schema.json) and an opaque revision. Writing sends the edited tree and its expected revision. A stale write fails and leaves the current resource intact. A node definition may declare `parameter_resource`. An explicit resource binding in a saved workflow also identifies a resource. Clients use the same node configuration entry point for inline values and declared resources. A filename extension carries no editing semantics.

A backend may publish a configurable stage that produces a parameter file. The registry declares its ordinary configuration and file output ports. In the saved workflow, `configuration` stores the instance values. At validation the backend checks the effective inputs and the materialization rules. At execution it resolves bindings, renders the file in the run and makes it available to downstream stages through the declared file connection. Templates, paths and serialization formats such as PRM, JSON and YAML are backend decisions. The same parameter tree applies to every format.

## Saved workflow

The [saved workflow schema](workflow-v1.schema.json) describes the canonical
graph. Each graph refers to a registry scope. Persist the public signatures
of the types used in that scope so the editor can display the graph offline.
Each endpoint names a stable port ID within its direction. The adapter maps
IDs to native indices. An added optional port or a reordered definition
leaves graphs using compatible ports executable.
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
the lifetime of the retained run.

## Observe and control

Discovery-only services implement `describe`. Execution services also
provide `validate`, `submit` and `status` by run ID. Services advertise optional requests such as `configure`, `cancel` and `replay` individually.
Run history and long polling are tracked in [#244](https://github.com/2listic/dealiiX-platform/issues/244). A client saves,
opens, validates and submits the same canonical workflow document.

Use the run ID for status, logs, controls and outputs. A status snapshot
associates each reported node state with a qualified ID. A failed state
includes an attributable diagnostic when available. Run phase distinguishes
queued, active and terminal outcomes. A terminal snapshot is stable.
A transport failure leaves the last known state in place.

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
in `node_paths`. An artifact read can address its producer by `node_path`.
An `artifact` reply includes an opaque `artifact_revision`. Pass it back on
every continuation with `offset > 0`. A changed revision yields `artifact_changed`.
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
