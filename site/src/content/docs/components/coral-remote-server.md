---
title: Coral Remote Server
description: Store and share platform projects through the project server.
---

Coral Remote Server provides user accounts, authentication, and project sharing through a REST API backed by SQLite. Its web interface lets users manage their projects and grant read or write access.

To run the service alongside the development platform:

```bash
docker compose up -d coral-remote-server
```

Configure simulation targets in the [remote execution guide](../../platform/guides/remote-setup/).

## Setup and reference

- [Quick start](https://github.com/2listic/coral-remote-server#quick-start), [web interface](https://github.com/2listic/coral-remote-server#web-interface), and [environment variables](https://github.com/2listic/coral-remote-server#environment-variables)
- [REST API and Swagger UI](https://github.com/2listic/coral-remote-server#api-documentation), Swagger specification in [JSON](https://github.com/2listic/coral-remote-server/blob/main/docs/swagger.json) and [YAML](https://github.com/2listic/coral-remote-server/blob/main/docs/swagger.yaml), and [API examples](https://github.com/2listic/coral-remote-server#example-usage)
- [Database schema](https://github.com/2listic/coral-remote-server#database-schema), [authentication and permissions](https://github.com/2listic/coral-remote-server#security-features), and [development and deployment](https://github.com/2listic/coral-remote-server#development)
