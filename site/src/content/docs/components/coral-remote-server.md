---
title: Coral Remote Server
description: Store and share platform projects through the project server.
---

Coral Remote Server provides user accounts, authentication, and project sharing through a REST API backed by SQLite. Its web interface lets users manage their projects and grant read or write access.

To run the service alongside the development platform:

```bash
docker compose up -d coral-remote-server
```

Use the [server repository](https://github.com/2listic/coral-remote-server) for standalone setup, environment variables, and API documentation. Configure simulation targets separately in the [remote execution guide](../../platform/guides/remote-setup/).
