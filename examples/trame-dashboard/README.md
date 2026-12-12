# Workflow dashboard with trame

This standalone Python player uses trame and Vuetify to display the same prepared mock workflow as the desktop dashboard. It loads the authored defaults and allowed outcomes from [dashboard-mock.json](../workflows/dashboard-mock.json), submits a fresh copy using the existing workflow protocol, and follows the returned run ID until it reaches a terminal state.

From the repository root, install the mock's Node.js dependencies with `npm ci`. In a Python virtual environment run:

```sh
python -m pip install -r examples/trame-dashboard/requirements.txt
python examples/trame-dashboard/dashboard.py --port 17850
```

Open [the local player](http://127.0.0.1:17850/), change **Iterations** from 2 to 5, and press **Start run**. Check **Last dashboard run** and the per-stage status. The fixture supplies the initial values again when the demo server restarts.

This is a local, single-session comparison for [#284](https://github.com/2listic/dealiiX-platform/issues/284). The server owns the run and its temporary mock profile. Python builds the interface, and Vue renders the widgets in the browser. The proposal opens a path toward VTK and ParaView views with trame; this example displays run and stage status.
