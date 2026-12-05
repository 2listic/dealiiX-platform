# Integrating a backend with the desktop

Start with `describe` to populate the editor. Add `validate`, `submit` and `status` for a backend that runs workflows. The backend owns placement, scheduling, MPI, storage and execution policy. The desktop builds its UI from the registry and advertised operations.

## Implement the integration in four steps

| Step | What the backend must provide |
| --- | --- |
| **1. Exchange messages** | For the desktop's subprocess transport, read one JSON request from stdin and write one final reply to stdout. Use numeric `version: 1` and echo `operation`. Return either `result` or a structured `error` with `code` and `message`. Send process logs to stderr. Start the command as `backend exchange` and send `{"version":1,"operation":"describe"}`. |
| **2. Publish the registry** | Return `__backend` with the service identity, supported `operations` and `registry_digest`. Publish `configuration_digest` as an empty string when the service omits `configure`. A configurable service publishes its editable tree and revision. Advertise `configuration_file: true` only if you accept `--configuration CONFIG_FILE`. Give each node type a stable ID within its scope and declare its ports, directions, types and connection limits. A `configuration` template enables the node editor. A delegated node exposes its child registry in `value.registry` so the desktop can open its graph. |
| **3. Validate and submit** | Accept the canonical workflow with the revisions from discovery. Resolve named endpoints against the live scoped registry and check features, types, directions, connection limits and cycles at every depth, including delegated graphs. `validate` starts no execution. `submit` retains the accepted snapshot and returns a run ID. A repeated `request_key` for the same request returns the same run ID. Reusing the key for different inputs yields a conflict. |
| **4. Report execution** | Let a new exchange process read `status` with the run ID. Report run phase and node states, with qualified IDs and snapshot paths where defined. Attach diagnostics to the affected node when possible. Keep terminal outcomes stable so the desktop can reopen a known run. |

## Publish a selection input

These two entries belong to the same registry. Dropping the solver’s Method input on the canvas creates a literal with `choices: ["CG", "GMRES"]`. The user edits the instance’s `value` from the dropdown.

```json
{
  "solve": {
    "type": "solve",
    "inputs": { "method": { "name": "Method", "type": "selection", "choices": ["CG", "GMRES"] } },
    "outputs": {}
  },
  "choose": {
    "type": "choose", "selection_source": true, "value": "CG",
    "inputs": {},
    "outputs": { "result": { "name": "Choice", "type": "selection", "choices": ["CG"] } }
  }
}
```

Check the output domain against the input domain in both `validate` and `submit`. An instance offering just `["CG"]` is compatible. One offering `["CG", "LU"]` fails even if the user selected `CG`.

## Expose configuration and generate parameter files

Publish a `configuration` template whenever a node has editable fields. The
same gear opens that JSON parameter tree on every node type. Use opaque
resource IDs and `read_parameters` and `write_parameters` when the values are
stored in a backend-owned file. Keep file parsing and serialization in the
backend.

A stage such as **Parameters** can use its instance configuration to generate
a file. Give it a normal file output and connect that file to its consumers.
The backend associates the instance values with an optional template and an
output path, validates the configuration and saves the effective file in the
run. The renderer can use the same tree regardless of the runtime format.

## Advertise the operations you support

| Desktop feature | What to expose |
| --- | --- |
| **Results and logs** | `outputs` and `artifact` let the desktop list and open results by run and producer. Return the declared format and preserve `artifact_revision` across chunk reads. Advertise `logs` for log access. |
| **Run controls** | Advertise `cancel`, `pause`, `resume` and `replay` individually. Report the resulting state through `status`. Replay creates a new run from the recorded inputs and binding rules. |
| **Editing and shared storage** | Advertise `configure` to enable the root settings editor. Apply saves against the expected configuration revision and return the updated registry. Advertise workflow collection and parameter resource operations independently. Use opaque resource IDs and enforce the expected revision on writes. Publish workflow writes atomically and return the committed revision for subsequent saves. The backend chooses the storage and transfer implementation. |
| **Partial execution** | If supported, return `partial_execution_available` with the unavailable node paths and a consent token. The desktop offers Proceed or Abort. Start partial work only after receiving that token for the same submission. |

## Verify in the desktop

- Load the registry and check that the palette, configuration editor and ports reflect its declarations.
- Save, reopen, validate and submit the same graph. Retry the submission with the same key and reconnect with the returned run ID.
- Exercise every advertised optional operation, including stale revisions and unavailable results where applicable.

[Contract and behavior](../schemas/workflow-contract-v1.md) · [Wire schemas and examples](../schemas/README.md)
