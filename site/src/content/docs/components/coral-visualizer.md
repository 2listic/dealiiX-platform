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

Open <http://127.0.0.1:8008/>. For viewer integration and the shared data path, see the [ImmersX tutorial stack](../../platform/guides/tutorial-stack/). The [visualizer repository](https://github.com/2listic/coral-visualizer) documents the Conda environment, Docker and Apptainer images, and viewer tools.
