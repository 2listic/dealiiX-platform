# Workflow dashboard editor

Import a prepared workflow in the desktop app. From the workflow root, use **Dashboard → Configure** in the sidebar under **Settings**. Each dashboard has a name and a collection of panels. Select the workflow's default view with **Set as default**. Within the selected view, add a panel and choose its items. The palette offers exposed inputs, run status, controls, stage status, text, images, CSV plots and artifact actions. Drag a panel by its heading and resize it from its lower-right corner. The **Earlier** and **Later** buttons change its reading order.

Use **Open dashboard** to preview the selected view and **Back to dashboard editor** to continue editing. The draft stays in memory during the switch. Select **Save dashboard** to save it with the workflow. From the graph editor, use **Dashboard → Open** to open the saved default view. Changing an input in the player affects the submitted run copy.

## Local mock

Run this from the repository root with Node.js 20.15 or newer.

```sh
npm run dashboard:demo
```

The command builds the desktop app and opens an isolated Electron profile. Use **Import / Export → Import Graph** to open the `dashboard-preview.json` printed by the command. Open **Dashboard → Open**, select **Simulation monitor**, then click **Start run**.

The mock executor replaces `preview.png` and `pressure.csv` in the same run directory as it runs. The chart plots `time` against `inlet_pressure` and `outlet_pressure`. The two files remain available after completion. Use **Save result** to copy the CSV out of the run directory. For another layout, choose **Results** in the dashboard selector. Use **Dashboard → Configure** to edit the views and save the demo workflow. **Frontend Settings → Preview refresh interval** controls how often a visible image or plot checks for a changed revision.

Run the Electron acceptance test against the same mock after building.

```sh
npm run build
npx playwright test e2e/dashboard-preview.spec.ts e2e/workflow-dashboard.spec.ts
```

The [dashboard schema](../schemas/dashboard-v1.schema.json) stores authored views and their artifact references. Follow design and acceptance tasks in [#284](https://github.com/2listic/dealiiX-platform/issues/284).
