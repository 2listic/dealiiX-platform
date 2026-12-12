"""Generate the Appsmith import file with native widgets and REST actions."""

import json
from pathlib import Path
from copy import deepcopy


PAGE = "Workflow"
URL = "http://dashboard-api:17847"
TITLE = "dealiiX Workflow Dashboard"


def widget(name, kind, bounds, *, bindings=(), events=(), **props):
    x, y, w, h = bounds
    return {
        "widgetId": name.lower(),
        "widgetName": name,
        "type": kind,
        "version": 1,
        "parentId": "0",
        "parentRowSpace": 10,
        "parentColumnSpace": 16,
        "leftColumn": x,
        "rightColumn": x + w,
        "topRow": y,
        "bottomRow": y + h,
        "isVisible": True,
        "isLoading": False,
        "dynamicHeight": "FIXED",
        "dynamicBindingPathList": [{"key": key} for key in bindings],
        "dynamicTriggerPathList": [{"key": key} for key in events],
        **props,
    }


def text(name, value, bounds, *, size="PARAGRAPH", color="#273B52", dynamic=False):
    return widget(
        name,
        "TEXT_WIDGET",
        bounds,
        bindings=["text"] if dynamic else [],
        text=value,
        fontSize=size,
        textColor=color,
        textAlign="LEFT",
        overflow="NONE",
    )


def action(name, method, path, *, load=False, body=""):
    bindings = []
    expressions = []
    for key, value in (("path", path), ("body", body)):
        if "{{" in value:
            bindings.append({"key": key})
            expressions.append(value.split("{{", 1)[1].rsplit("}}", 1)[0].strip())
    definition = {
        "name": name,
        "pageId": PAGE,
        "datasource": {
            "name": "DEFAULT_REST_DATASOURCE",
            "pluginId": "restapi-plugin",
            "datasourceConfiguration": {"url": URL},
            "isValid": True,
        },
        "actionConfiguration": {
            "timeoutInMillisecond": 15000,
            "paginationType": "NONE",
            "path": path,
            "httpMethod": method,
            "httpVersion": "HTTP11",
            "headers": (
                [{"key": "Content-Type", "value": "application/json"}] if body else []
            ),
            "queryParameters": [],
            "encodeParamsToggle": True,
            "body": body,
            "bodyFormData": [],
            "pluginSpecifiedTemplates": [{"value": False}],
            "formData": {"apiContentType": "application/json" if body else "none"},
        },
        "runBehaviour": "ON_PAGE_LOAD" if load else "MANUAL",
        "userSetOnLoad": True,
        "confirmBeforeExecute": False,
        "dynamicBindingPathList": bindings,
        "jsonPathKeys": expressions,
        "isValid": True,
    }
    return {
        "id": f"{PAGE}_{name}",
        "pluginType": "API",
        "pluginId": "restapi-plugin",
        "unpublishedAction": definition,
        "publishedAction": deepcopy(definition),
    }


def export():
    draft = "{ message: Message.text, iterations: Iterations.text, enabled: Enabled.isChecked, outcome: Outcome.selectedOptionValue }"
    active_run = "appsmith.store.dashboardRun"
    widgets = [
        text("Eyebrow", "dealiiX Platform", (4, 3, 43, 3), color="#464DB2"),
        text("DashboardTitle", "Workflow dashboard", (4, 6, 43, 5), size="HEADING1"),
        text("WorkflowFile", "dashboard-mock.json", (4, 12, 43, 3), color="#576B81"),
        text("InputsTitle", "Run inputs", (4, 18, 30, 4), size="HEADING2"),
        widget(
            "Message",
            "INPUT_WIDGET_V2",
            (4, 23, 30, 7),
            bindings=["defaultText"],
            label="Message",
            labelPosition="Top",
            inputType="TEXT",
            defaultText="{{ GetWorkflow.data?.defaults?.message ?? '' }}",
            isRequired=True,
        ),
        widget(
            "Iterations",
            "INPUT_WIDGET_V2",
            (4, 32, 30, 7),
            bindings=["defaultText"],
            label="Iterations",
            labelPosition="Top",
            inputType="NUMBER",
            defaultText="{{ String(GetWorkflow.data?.defaults?.iterations ?? '') }}",
            isRequired=True,
        ),
        widget(
            "Outcome",
            "SELECT_WIDGET",
            (4, 41, 30, 7),
            bindings=["sourceData", "defaultOptionValue"],
            labelText="Outcome",
            labelPosition="Top",
            sourceData="{{ (GetWorkflow.data?.outcomes ?? []).map(value => ({label: value, value})) }}",
            optionLabel="label",
            optionValue="value",
            defaultOptionValue="{{ GetWorkflow.data?.defaults?.outcome ?? '' }}",
            isRequired=True,
        ),
        widget(
            "Enabled",
            "CHECKBOX_WIDGET",
            (4, 50, 30, 4),
            bindings=["defaultCheckedState"],
            label="Enabled",
            defaultCheckedState="{{ !!GetWorkflow.data?.defaults?.enabled }}",
        ),
        widget(
            "StartButton",
            "BUTTON_WIDGET",
            (4, 56, 13, 5),
            bindings=["isDisabled"],
            events=["onClick"],
            text="Start run",
            buttonColor="#464DB2",
            buttonVariant="PRIMARY",
            isDisabled="{{ !GetWorkflow.data?.defaults || !Iterations.isValid || !Outcome.selectedOptionValue || StartRun.isLoading }}",
            onClick="{{ StartRun.run("
            + draft
            + ").then(run => storeValue('dashboardRun', run, false)).catch(error => showAlert(error.message, 'error')) }}",
        ),
        text("StatusTitle", "Last dashboard run", (39, 18, 22, 4), size="HEADING2"),
        text(
            "Status",
            "{{ " + active_run + "?.state || 'No run submitted' }}",
            (39, 23, 22, 4),
            size="HEADING3",
            color="#464DB2",
            dynamic=True,
        ),
        text(
            "RunId",
            "{{ appsmith.store.dashboardRun?.run_id || '' }}",
            (39, 28, 22, 5),
            dynamic=True,
        ),
        text(
            "Progress",
            "{{ appsmith.store.dashboardRun?.run_id ? "
            + active_run
            + ".finished + ' of ' + "
            + active_run
            + ".total + ' stages finished' : '' }}",
            (39, 34, 22, 4),
            dynamic=True,
        ),
        text(
            "Error",
            "{{ " + active_run + "?.error || '' }}",
            (39, 39, 22, 5),
            color="#9B2635",
            dynamic=True,
        ),
        widget(
            "RefreshButton",
            "BUTTON_WIDGET",
            (39, 46, 16, 5),
            bindings=["isDisabled"],
            events=["onClick"],
            text="Refresh status",
            buttonColor="#464DB2",
            buttonVariant="SECONDARY",
            isDisabled="{{ !appsmith.store.dashboardRun?.run_id || ReadRun.isLoading }}",
            onClick="{{ ReadRun.run({ runId: appsmith.store.dashboardRun.run_id }).then(run => storeValue('dashboardRun', run, false)).catch(error => showAlert(error.message, 'error')) }}",
        ),
    ]
    layout = {
        "id": PAGE,
        "viewMode": False,
        "validOnPageLoadActions": True,
        "layoutOnLoadActions": [
            [
                {
                    "id": f"{PAGE}_GetWorkflow",
                    "name": "GetWorkflow",
                    "pluginType": "API",
                    "jsonPathKeys": [],
                    "timeoutInMillisecond": 15000,
                }
            ]
        ],
        "dsl": {
            "widgetId": "0",
            "widgetName": "MainContainer",
            "type": "CANVAS_WIDGET",
            "version": 95,
            "containerStyle": "none",
            "backgroundColor": "#F5F7FB",
            "parentRowSpace": 1,
            "parentColumnSpace": 1,
            "snapRows": 125,
            "snapColumns": 64,
            "topRow": 0,
            "bottomRow": 690,
            "leftColumn": 0,
            "rightColumn": 1024,
            "minHeight": 690,
            "canExtend": True,
            "detachFromLayout": True,
            "dynamicBindingPathList": [],
            "dynamicTriggerPathList": [],
            "children": widgets,
        },
    }
    page = {"name": PAGE, "slug": "workflow", "layouts": [layout]}
    pages = [{"id": PAGE, "isDefault": True}]
    detail = {"appPositioning": {"type": "FIXED"}}
    return {
        "artifactJsonType": "APPLICATION",
        "clientSchemaVersion": 2,
        "serverSchemaVersion": 11,
        "exportedApplication": {
            "name": TITLE,
            "slug": "dealiix-workflow-dashboard",
            "isPublic": False,
            "pages": pages,
            "publishedPages": pages,
            "evaluationVersion": 2,
            "applicationVersion": 2,
            "unpublishedApplicationDetail": detail,
            "publishedApplicationDetail": detail,
        },
        "pageList": [{"unpublishedPage": page, "publishedPage": deepcopy(page)}],
        "actionList": [
            action("GetWorkflow", "GET", "/workflow", load=True),
            action(
                "StartRun", "POST", "/runs", body="{{ JSON.stringify(this.params) }}"
            ),
            action("ReadRun", "GET", "/runs/{{ this.params.runId }}"),
        ],
        "datasourceList": [],
        "actionCollectionList": [],
        "customJSLibList": [],
    }


if __name__ == "__main__":
    Path(__file__).with_name("workflow-dashboard.json").write_text(
        json.dumps(export(), indent=2) + "\n"
    )
