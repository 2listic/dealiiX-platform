"""Local REST datasource for the Appsmith dashboard proposal."""

from argparse import ArgumentParser
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import re

from mock_workflow import MockWorkflow, TERMINAL


def serve(workflow, host, port=17847):
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path == "/workflow":
                self.reply(
                    HTTPStatus.OK,
                    {
                        "defaults": {
                            **workflow.defaults,
                            "iterations": int(workflow.defaults["iterations"]),
                            "enabled": workflow.defaults["enabled"] == "true",
                        },
                        "outcomes": workflow.outcomes,
                    },
                )
                return
            match = re.fullmatch(r"/runs/(run-[a-f0-9]{32})", self.path)
            if not match:
                self.reply(HTTPStatus.NOT_FOUND, {"message": "Unknown endpoint"})
                return
            self.run_call(lambda: workflow.status(match[1]))

        def do_POST(self):
            if self.path != "/runs":
                self.reply(HTTPStatus.NOT_FOUND, {"message": "Unknown endpoint"})
                return
            try:
                size = int(self.headers.get("Content-Length", "0"))
                if not 0 < size <= 8192:
                    raise ValueError("Expected a JSON body of up to 8192 bytes.")
                values = json.loads(self.rfile.read(size))
                if not isinstance(values, dict):
                    raise ValueError("Expected an object with run inputs.")
            except ValueError as error:
                self.reply(HTTPStatus.BAD_REQUEST, {"message": str(error)})
                return
            self.run_call(lambda: workflow.submit(values))

        def run_call(self, action):
            try:
                run = action()
            except ValueError as error:
                self.reply(HTTPStatus.BAD_REQUEST, {"message": str(error)})
                return
            except RuntimeError as error:
                self.reply(HTTPStatus.UNPROCESSABLE_ENTITY, {"message": str(error)})
                return
            except Exception:
                self.log_error("Mock exchange failed")
                self.reply(HTTPStatus.BAD_GATEWAY, {"message": "Mock exchange failed"})
                return
            states = [node["state"] for node in run["nodes"].values()]
            self.reply(
                HTTPStatus.OK,
                {
                    "run_id": run["run_id"],
                    "state": run["state"],
                    "finished": sum(
                        state in TERMINAL | {"skipped"} for state in states
                    ),
                    "total": len(states),
                    "error": run.get("error", {}).get("message"),
                },
            )

        def reply(self, status, payload):
            content = json.dumps(payload).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(content)))
            self.end_headers()
            self.wfile.write(content)

    with ThreadingHTTPServer((host, port), Handler) as server:
        print(
            f"Dashboard mock datasource listening on http://{host}:{port}", flush=True
        )
        server.serve_forever()


if __name__ == "__main__":
    parser = ArgumentParser()
    parser.add_argument("--host", default="127.0.0.1")
    serve(MockWorkflow(), parser.parse_args().host)
