---
title: Coral Visualizer
description: Open VTK meshes and simulation fields in the ParaView-based viewer.
---

Coral Visualizer provides a browser interface for inspecting VTK data. It uses ParaView and Trame for rendering, filtering, mesh selection, and editing. The platform can open it with files available to the visualizer service.

## View local results

Mount a directory containing your result files and start the published container:

```bash
docker run --rm -p 127.0.0.1:8008:8080 \
  --user "$(id -u):$(id -g)" \
  -v "$PWD/data:/deploy/data" \
  ghcr.io/2listic/coral-visualizer:main
```

Open <http://127.0.0.1:8008/>. For viewer integration and the shared data path, see the [ImmersX tutorial stack](../../platform/guides/tutorial-stack/).

## Setup and operations

- [Conda installation](https://github.com/2listic/coral-visualizer#installation), [Docker](https://github.com/2listic/coral-visualizer#usage-with-docker), and [Apptainer or Singularity](https://github.com/2listic/coral-visualizer#usage-with-apptainersingularity)
- [Dependency matrix](https://github.com/2listic/coral-visualizer#dependency-matrix), [troubleshooting](https://github.com/2listic/coral-visualizer#troubleshooting), and [VTU and ParaView tools](https://github.com/2listic/coral-visualizer#tools)

## Architecture and development

- [UI structure](https://github.com/2listic/coral-visualizer/blob/main/docs/ui_structure.md) and [backend refactoring notes](https://github.com/2listic/coral-visualizer/blob/main/docs/backend_refactor.md)
- [Logic flows](https://github.com/2listic/coral-visualizer/blob/main/docs/logic_flows/logic_flows.md) for [startup and loading](https://github.com/2listic/coral-visualizer/blob/main/docs/logic_flows/startup_load.md), [rendering](https://github.com/2listic/coral-visualizer/blob/main/docs/logic_flows/rendering.md), [color](https://github.com/2listic/coral-visualizer/blob/main/docs/logic_flows/color.md), [filters](https://github.com/2listic/coral-visualizer/blob/main/docs/logic_flows/filters.md), [picking](https://github.com/2listic/coral-visualizer/blob/main/docs/logic_flows/picking.md), and [editing sessions](https://github.com/2listic/coral-visualizer/blob/main/docs/logic_flows/edit_session.md)
- [Tests](https://github.com/2listic/coral-visualizer#tests), [CI](https://github.com/2listic/coral-visualizer#cicd), and [repository conventions](https://github.com/2listic/coral-visualizer/blob/main/CLAUDE.md)
- [Development to-do list](https://github.com/2listic/coral-visualizer/blob/main/docs/TODO.md) and [archived migration log](https://github.com/2listic/coral-visualizer/blob/main/docs/archived/MIGRATION_LOG.md)
