---
title: coral-python
description: Expose Python functions and types as workflow nodes with a CORAL-compatible CLI.
---

The Python implementation provides a typed graph runtime in `coral-core` and the `coral` CLI through `coral-app`. Plugins register nodes through Python package entry points. The repository includes examples using PhiFlow and py-pde, as well as math and string plugins.

## Choose a setup

- **Run from wheels.** With Python 3.12 or newer and the project wheels in `dist/`, run `python -m pip install --find-links dist coral-app` in your environment. Install any plugin wheels the graph needs from the same directory.
- **Develop from source.** Clone [coral-python](https://github.com/2listic/coral-python), run `uv sync` in the checkout, and use `uv run coral --help` to check the CLI.

Run `coral register` to generate the registry and `coral run path/to/workflow.json` to execute a graph. Put `-p` and a comma-separated list of plugin names before the subcommand when selecting specific plugins.

## Connect the platform

Set the platform's CORAL binary path to the installed `coral` executable or the workspace's `coral-py` launcher. Set the CORAL plugin field to the list of Python plugin names. See the [launcher instructions](https://github.com/2listic/coral-python#coral-launcher-for-the-dealiix-platform) for the two setups and the [onboarding guide](https://github.com/2listic/coral-python/blob/main/docs/ONBOARDING.md) to add a library.
