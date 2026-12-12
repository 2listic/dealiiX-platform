# Workflow dashboard with Appsmith

This proposal uses Appsmith Community Edition as a standalone player. Native widgets display the prepared workflow's four inputs and the last run. Three REST queries load the authored defaults, submit a copy, and read the status by run ID. The datasource runs only the repository's [dashboard mock workflow](../workflows/dashboard-mock.json).

From the repository root:

```sh
docker compose -f examples/appsmith-dashboard/compose.yaml up --build -d
```

Open [the local Appsmith instance](http://127.0.0.1:17848/). In your workspace, choose **Import application** and select [workflow-dashboard.json](workflow-dashboard.json). Deploy the imported app. In the player, change **Iterations** to 5, select **Start run**, then select **Refresh status** until the run finishes. The mock reports one finished stage.

The compose file serves Appsmith on loopback. The REST datasource uses the internal service name `dashboard-api`, which resolves inside the compose network. The gateway needs no published port. The app can be rearranged in the Appsmith editor and exported as JSON. To regenerate this particular proposal from source, run `python examples/appsmith-dashboard/make_export.py`.

This is a mock-backed comparison for [#284](https://github.com/2listic/dealiiX-platform/issues/284). Its layout is stored by Appsmith, separately from the workflow document. Selecting outputs and deploying a live execution service require further integration. See the [Appsmith REST API guide](https://docs.appsmith.com/connect-data/reference/rest-api).
