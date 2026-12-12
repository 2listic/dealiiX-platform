"""Standalone trame player for the prepared dashboard example."""

import asyncio

from trame.app import get_server
from trame.ui.vuetify3 import VAppLayout
from trame.widgets import html, vuetify3 as v3

from mock_workflow import MockWorkflow, TERMINAL


def build_player(workflow):
    server = get_server(client_type="vue3")
    state = server.state
    defaults = workflow.defaults
    state.update(
        {
            "message": defaults["message"],
            "iterations": defaults["iterations"],
            "enabled": defaults["enabled"] == "true",
            "outcome": defaults["outcome"],
            "outcomes": workflow.outcomes,
            "busy": False,
            "error": "",
            "run_id": "",
            "run_state": "",
            "stages": [],
            "finished": 0,
        }
    )

    def publish(run):
        stages = [
            {"name": " / ".join(node.get("node_path") or [key]), "state": node["state"]}
            for key, node in run["nodes"].items()
        ]
        with state:
            state.run_id = run["run_id"]
            state.run_state = run["state"]
            state.stages = stages
            state.finished = sum(
                stage["state"] in TERMINAL | {"skipped"} for stage in stages
            )
            state.error = run.get("error", {}).get("message", "")

    async def start_run(message, iterations, enabled, outcome):
        if state.busy:
            return
        with state:
            state.busy = True
            state.error = ""
        try:
            run = await asyncio.to_thread(
                workflow.submit,
                {
                    "message": message,
                    "iterations": iterations,
                    "enabled": enabled,
                    "outcome": outcome,
                },
            )
            publish(run)
            while run["state"] not in TERMINAL:
                await asyncio.sleep(0.35)
                run = await asyncio.to_thread(workflow.status, run["run_id"])
                publish(run)
        except Exception as error:
            with state:
                state.error = str(error)
        finally:
            with state:
                state.busy = False

    with VAppLayout(server) as ui:
        ui.root.theme = "light"
        with v3.VMain(classes="bg-blue-grey-lighten-5"):
            with v3.VContainer(classes="py-12", style="max-width: 1120px"):
                html.P("dealiiX Platform", classes="text-overline text-indigo-darken-2")
                html.H1(
                    "Workflow dashboard",
                    classes="text-h3 font-weight-bold text-blue-grey-darken-4",
                )
                html.P(
                    "dashboard-mock.json",
                    classes="text-body-1 mt-2 mb-7 text-blue-grey-darken-1",
                )
                with v3.VRow():
                    with v3.VCol(cols=12, md=7):
                        with v3.VCard(variant="flat", rounded="lg", border=True):
                            v3.VCardTitle("Run inputs", classes="px-6 pt-5")
                            with v3.VCardText(classes="px-6"):
                                v3.VTextField(
                                    label="Message",
                                    v_model=("message",),
                                    variant="outlined",
                                )
                                v3.VTextField(
                                    label="Iterations",
                                    v_model=("iterations",),
                                    type="number",
                                    min=0,
                                    step=1,
                                    variant="outlined",
                                )
                                v3.VSelect(
                                    label="Outcome",
                                    v_model=("outcome",),
                                    items=("outcomes",),
                                    variant="outlined",
                                )
                                v3.VCheckbox(
                                    label="Enabled",
                                    v_model=("enabled",),
                                    hide_details=True,
                                )
                                v3.VBtn(
                                    "Start run",
                                    click=(
                                        start_run,
                                        "[message, iterations, enabled, outcome]",
                                    ),
                                    color="indigo-darken-2",
                                    loading=("busy",),
                                    classes="mt-4",
                                )
                            v3.VAlert(
                                "{{ error }}",
                                v_if="error",
                                type="error",
                                variant="tonal",
                                classes="ma-4",
                            )
                    with v3.VCol(cols=12, md=5):
                        with v3.VCard(variant="flat", rounded="lg", border=True):
                            v3.VCardTitle("Last dashboard run", classes="px-6 pt-5")
                            with v3.VCardText(classes="px-6"), html.Div(
                                raw_attrs=['role="status"']
                            ):
                                html.P("No run submitted.", v_if="!run_id")
                                with html.Div(v_else=True):
                                    v3.VChip(
                                        "{{ run_state }}",
                                        color="indigo-darken-2",
                                        variant="tonal",
                                    )
                                    html.P(
                                        "{{ run_id }}",
                                        classes="text-caption my-3",
                                        style="overflow-wrap: anywhere",
                                    )
                                    v3.VProgressLinear(
                                        v_if="stages.length",
                                        model_value=(
                                            "stages.length ? 100 * finished / stages.length : 0",
                                        ),
                                        color="indigo-darken-2",
                                        rounded=True,
                                        height=8,
                                    )
                                    html.P(
                                        "{{ finished }} of {{ stages.length }} stages finished",
                                        v_if="stages.length",
                                        classes="text-body-2 mt-2",
                                    )
                        with v3.VCard(
                            v_if="stages.length",
                            variant="flat",
                            rounded="lg",
                            border=True,
                            classes="mt-6",
                        ):
                            v3.VCardTitle("Run stages", classes="px-6 pt-5")
                            with v3.VList(classes="px-4"):
                                v3.VListItem(
                                    v_for="stage in stages",
                                    key=("stage.name",),
                                    title=("stage.name",),
                                    subtitle=("stage.state",),
                                )
    return server


if __name__ == "__main__":
    build_player(MockWorkflow()).start(host="127.0.0.1", open_browser=False)
