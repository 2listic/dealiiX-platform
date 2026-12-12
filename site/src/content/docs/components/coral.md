---
title: CORAL
description: Build and execute typed computational graphs in C++.
---

CORAL is the C++ library and command-line runner for computational graphs. A graph connects callable nodes through typed ports. Plugins make library types and operations available at runtime, and the platform reads the resulting registry when populating the editor.

## Build the runner

```bash
git clone --recurse-submodules https://github.com/2listic/coral.git
cd coral
cmake -S . -B build -DCMAKE_BUILD_TYPE=Release
cmake --build build --parallel
```

The build includes the core library and the CLI. The optional deal.II plugin requires a deal.II installation discoverable by CMake. Follow [CORAL locally](../../platform/guides/run-coral-local/) to configure the executable and plugin in the editor and to try a graph.

## Extend CORAL

Start with the [build and installation options](https://github.com/2listic/coral#build-system-cmake) and the [plugin and registry guide](https://github.com/2listic/coral#backend-plugins-and-registries). The repository includes a deal.II plugin under [backends/dealii](https://github.com/2listic/coral/tree/main/backends/dealii).

## C++ and command-line reference

- [Core architecture](https://github.com/2listic/coral#core-architecture), [type registration](https://github.com/2listic/coral#type-registration-system), and the [C++ API reference](https://github.com/2listic/coral#api-reference-user-facing)
- [Execution model](https://github.com/2listic/coral#execution-model), [JSON serialization](https://github.com/2listic/coral#json-serialization), and the [C++ example](https://github.com/2listic/coral#example-usage)
- [Command-line examples](https://github.com/2listic/coral#prectical-usage) and the [container image](https://github.com/2listic/coral#container-image)

## Contributing

- [Contribution guide](https://github.com/2listic/coral/blob/main/CONTRIBUTING.md) and [design notes by issue](https://github.com/2listic/coral/tree/main/issues)
- [Tests](https://github.com/2listic/coral#tests) and [deal.II test output](https://github.com/2listic/coral/blob/main/backends/dealii/tests/TEST_OUTPUT_USAGE.md)
- [Generated Doxygen files](https://github.com/2listic/coral/tree/gh-pages) and [Doxygen build configuration](https://github.com/2listic/coral/blob/main/doc/Doxyfile)
