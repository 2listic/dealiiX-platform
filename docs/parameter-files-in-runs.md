# Parameter files in runs

Open the node's **Configure** gear to edit its parameter tree. A workflow
stores inline values in `configuration`. An existing backend-owned resource
opens in the same editor and is read and written through the backend with a
revision check. A bare string literal can still carry a file path.

## Generate a parameter file

The Python backend's **Parameters** node produces a normal File output.
Configure the node from its gear and connect its **Output files** port to a
File node with the declared output path. Connect that File node to every
solver that reads it. The backend can seed the values from a PRM, JSON or YAML
template. The template and output format are installation settings. Without a
template, the default **Parameters** entry starts with an empty tree and writes
`parameters.json`.

## Use an existing CORAL parameter resource

For a workflow with an explicit resource binding, expose entries from the
gear to connect values. At submit the Python CORAL adapter writes a run copy
with the connected values and passes the copy's absolute path to the solver.
The adapter preserves unrelated members when the resource sits inside a CORAL
request. A missing resource stops validation or submission with its path.

On the main canvas, **Import / Export → Save** writes the workflow back to its
local file or remote collection. **Download Graph** creates a local copy. Each
run keeps its own resolved parameter file.
