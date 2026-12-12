"""Run the prepared dashboard example through the repository's protocol mock."""

import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from uuid import uuid4


ROOT = Path(__file__).resolve().parents[2]
WORKFLOW = ROOT / "examples/workflows/dashboard-mock.json"
MOCK = ROOT / "test_files/protocol-mock/backend.cjs"
TERMINAL = {"succeeded", "failed", "cancelled"}


class MockWorkflow:
    def __init__(self):
        self._storage = TemporaryDirectory(prefix="dealiix-dashboard-")
        self.profile = Path(self._storage.name) / "profile.json"
        self.profile.write_text(
            json.dumps(
                {
                    "backend": {"id": "mock"},
                    "configuration": {
                        "Greeting": {
                            "value": "hello",
                            "default_value": "hello",
                            "documentation": "",
                            "pattern": "[Anything]",
                            "pattern_description": "[Anything]",
                        }
                    },
                }
            )
        )
        document = self._workflow()
        stage = document["workflow"]["nodes"]["0"]
        self.defaults = stage["configuration"]
        self.outcomes = next(
            exposure["choices"]
            for exposure in stage["configuration_exposures"]["exposures"]
            if exposure["path"] == ["outcome"]
        )
        backend = self._exchange("describe")["__backend"]
        self._revisions = {
            key: backend[key] for key in ("configuration_digest", "registry_digest")
        }

    def _workflow(self):
        return json.loads(WORKFLOW.read_text())

    def _exchange(self, operation, **arguments):
        reply = subprocess.run(
            ["node", str(MOCK), "--configuration", str(self.profile), "exchange"],
            input=json.dumps({"version": 1, "operation": operation, **arguments}),
            capture_output=True,
            text=True,
            timeout=15,
            cwd=ROOT,
            check=True,
        )
        envelope = json.loads(reply.stdout)
        if "error" in envelope:
            raise RuntimeError(envelope["error"]["message"])
        return envelope["result"]

    def submit(self, values):
        message = values.get("message")
        iterations = str(values.get("iterations", ""))
        enabled = values.get("enabled")
        outcome = values.get("outcome")
        if (
            not isinstance(message, str)
            or not iterations.isascii()
            or not iterations.isdecimal()
        ):
            raise ValueError(
                "Enter a message and a non-negative integer iteration count."
            )
        if not isinstance(enabled, bool) or outcome not in self.outcomes:
            raise ValueError("Choose a supported outcome and a boolean enabled value.")
        workflow = self._workflow()
        workflow["workflow"]["nodes"]["0"]["configuration"].update(
            message=message,
            iterations=iterations,
            enabled=str(enabled).lower(),
            outcome=outcome,
        )
        return self._exchange(
            "submit", network=workflow, request_key=uuid4().hex, **self._revisions
        )

    def status(self, run_id):
        return self._exchange("status", run_id=run_id)
