# GridStack dashboard proposal

1. Open a prepared workflow in the desktop app. The protocol mock example in the [dashboard guide](workflow-dashboard.md) works for this demonstration.
2. Open **Run → Workflow dashboard**, then select **Edit layout**.
3. Drag any title to move its panel, or drag the lower-right corner to resize it. **Reset layout** restores the starting arrangement.
4. Select **Apply layout**, return to the editor, and use **Import / Export → Save**. Reopen the workflow to see the saved layout. Closing the dashboard while editing discards unapplied movements.

The dashboard starts in player mode. Narrow windows show one column. The three panels show the prepared inputs, the submitted run, and individual stages reported by the backend. GridStack owns panel coordinates and Svelte renders their content. The workflow saves only panel IDs and dimensions in `extensions["dealiix.dashboard.v1"]`.

The prototype has a fixed set of panels. Choosing scientific outputs and connecting them to viewers remain part of [#284](https://github.com/2listic/dealiiX-platform/issues/284). A keyboard interaction for moving and resizing panels also needs design review.

Run `npm run build` and `npx playwright test e2e/workflow-dashboard.spec.ts` to check dragging, resizing, execution and layout save and reopen against the mock.
