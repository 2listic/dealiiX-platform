FROM node:22-bookworm-slim AS node
WORKDIR /dependencies
COPY examples/appsmith-dashboard/package.json examples/appsmith-dashboard/package-lock.json ./
RUN npm ci --ignore-scripts

FROM python:3.10-slim-bookworm
WORKDIR /app
COPY --from=node /usr/local/bin/node /usr/local/bin/node
COPY --from=node /dependencies/node_modules ./node_modules
COPY protocol ./protocol
COPY schemas ./schemas
COPY test_files/protocol-mock ./test_files/protocol-mock
COPY examples/workflows/dashboard-mock.json ./examples/workflows/dashboard-mock.json
COPY examples/appsmith-dashboard/gateway.py examples/appsmith-dashboard/mock_workflow.py ./examples/appsmith-dashboard/
USER 65534:65534
CMD ["python", "examples/appsmith-dashboard/gateway.py", "--host", "0.0.0.0"]
