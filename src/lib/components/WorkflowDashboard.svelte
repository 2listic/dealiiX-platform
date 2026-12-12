<script lang="ts">
  import { onDestroy, tick } from 'svelte'
  import { GridStack } from 'gridstack'
  import 'gridstack/dist/gridstack.min.css'
  import {
    dashboardKey,
    declaredArtifacts,
    readDashboards,
    validGridPosition,
    type DashboardDocument,
    type DashboardItem,
    type DashboardPanel,
  } from '../dashboard/model'
  import type { RunArtifact, WorkflowDocument } from '../types/executionService'
  import { workflowService } from '../stores/workflowService.svelte'
  import { dashboardFields } from '../parameters/dashboardFields'
  import { confirmAction } from '../stores/confirmation.svelte'
  import Button from './layout/Button.svelte'
  import DashboardArtifact from './DashboardArtifact.svelte'

  let {
    onsave,
    onopen,
  }: {
    onsave: (_dashboard: DashboardDocument) => Promise<boolean>
    onopen: (_artifact: RunArtifact) => void
  } = $props()

  let dialog: HTMLDialogElement
  let gridElement: HTMLDivElement
  let grid = $state.raw<GridStack | null>(null)
  let editing = $state(false)
  let shown = $state(false)
  let narrow = $state(false)
  let workflow = $state.raw<WorkflowDocument>()
  let title = $state('')
  let config = $state(readDashboards(undefined))
  let viewId = $state('')
  let panelId = $state('')
  let itemKind = $state<DashboardItem['kind']>('image')
  let artifactIndex = $state(-1)
  let text = $state('')
  let csvX = $state('')
  let csvY = $state('')
  let runId = $state('')
  let runIds = $state<string[]>([])
  let saving = $state(false)
  let pending = $state(false)
  let error = $state('')
  const view = $derived(config.views[viewId])
  const groups = $derived(workflow ? dashboardFields(workflow) : [])
  const declared = $derived(
    workflow ? declaredArtifacts(workflow.workflow) : []
  )
  const sources = $derived(
    declared.filter(({ source }) =>
      itemKind === 'image'
        ? /\.(png|jpe?g|gif|webp)$/i.test(source.name)
        : itemKind === 'csv_plot'
          ? /\.csv$/i.test(source.name)
          : true
    )
  )
  const run = $derived(workflowService.getRun(runId))
  const states = $derived(Object.values(run?.nodes ?? {}))
  const finished = $derived(
    states.filter((node) =>
      ['succeeded', 'skipped', 'failed', 'cancelled'].includes(node.state)
    ).length
  )
  const active = $derived(run?.state === 'queued' || run?.state === 'running')
  const scheduling = $derived(run?.scheduling?.state)
  const schedulingOperation = $derived(
    scheduling === 'draining' || scheduling === 'paused' ? 'resume' : 'pause'
  )
  const itemLabels = {
    inputs: 'Exposed inputs',
    run_controls: 'Run controls',
    run_status: 'Run status',
    stages: 'Run stages',
    text: 'Text',
    image: 'Image',
    csv_plot: 'CSV plot',
    open_artifact: 'Open result',
  }

  /** Open the authoring view or player using the saved default dashboard. */
  export async function open(
    source: WorkflowDocument,
    label: string,
    configure = false
  ) {
    workflow = { ...source, workflow: structuredClone(source.workflow) }
    title = label
    editing = configure
    config = readDashboards(source.extensions?.[dashboardKey])
    viewId = config.default_view
    panelId = config.views[viewId].panels[0]?.id ?? ''
    artifactIndex = -1
    error = ''
    shown = true
    await tick()
    dialog.showModal()
    initializeGrid()
  }

  function initializeGrid() {
    if (!shown || !view || !gridElement) return
    const elements =
      gridElement.querySelectorAll<HTMLDivElement>('[data-panel]')
    view.panels.forEach((panel, index) => {
      const element = elements[index]
      if (!element) return
      element.setAttribute('gs-id', panel.id)
      element.setAttribute('gs-min-w', '2')
      element.setAttribute('gs-min-h', '2')
      const position = panel.grid
      for (const key of ['x', 'y', 'w', 'h'] as const) {
        if (position && validGridPosition(position))
          element.setAttribute('gs-' + key, String(position[key]))
        else if (key === 'w') element.setAttribute('gs-w', '6')
        else if (key === 'h') element.setAttribute('gs-h', '6')
        else element.removeAttribute('gs-' + key)
      }
    })
    grid = GridStack.init(
      {
        column: 12,
        cellHeight: 52,
        margin: 8,
        mode: 'float',
        staticGrid: !editing,
        handle: '.panel-handle',
        alwaysShowResizeHandle: true,
        columnOpts: { breakpoints: [{ w: 660, c: 1, layout: 'list' }] },
        maxRow: 200,
      },
      gridElement
    )
  }

  function destroyGrid() {
    grid?.destroy(false)
    grid = null
  }

  function close() {
    destroyGrid()
    shown = false
  }

  onDestroy(destroyGrid)

  $effect(() => {
    grid?.setStatic(!editing || narrow)
  })

  function capturePositions() {
    if (!grid || grid.getColumn() !== 12 || !view) return
    const items = grid.save(false, false, undefined, 12)
    if (!Array.isArray(items)) return
    for (const panel of view.panels) {
      const item = items.find((item) => item.id === panel.id)
      if (!item || !validGridPosition(item)) continue
      const { x, y, w, h } = item
      panel.grid = { x, y, w, h }
    }
  }

  async function editGrid(change: () => void) {
    if (editing) capturePositions()
    destroyGrid()
    change()
    await tick()
    initializeGrid()
  }

  const toggleMode = () =>
    editGrid(() => {
      editing = !editing
      error = ''
    })

  const selectView = (id: string) =>
    editGrid(() => {
      viewId = id
      panelId = config.views[id].panels[0]?.id ?? ''
    })

  const addView = () =>
    editGrid(() => {
      viewId = crypto.randomUUID()
      config.views[viewId] = { name: 'New dashboard', panels: [] }
      panelId = ''
    })

  function addPanel() {
    if (!view) return
    const id = crypto.randomUUID()
    const label = 'Panel ' + (view.panels.length + 1)
    void editGrid(() => {
      view.panels.push({ id, label, items: [] })
      panelId = id
    })
  }

  function removePanel(panel: DashboardPanel) {
    void editGrid(() => {
      view.panels = view.panels.filter((item) => item.id !== panel.id)
      if (panelId === panel.id) panelId = view.panels[0]?.id ?? ''
    })
  }

  function movePanel(index: number, delta: number) {
    void editGrid(() => {
      const panels = [...view.panels]
      const [panel] = panels.splice(index, 1)
      panels.splice(index + delta, 0, panel)
      view.panels = panels
    })
  }

  const wantsSource = $derived(
    ['image', 'csv_plot', 'open_artifact'].includes(itemKind)
  )
  const yColumns = $derived([
    ...new Set(
      csvY
        .split(',')
        .map((name) => name.trim())
        .filter(Boolean)
    ),
  ])

  function addItem() {
    const panel = view.panels.find((panel) => panel.id === panelId)
    if (!panel) return
    const id = crypto.randomUUID()
    const selected = sources[artifactIndex]?.source
    if (itemKind === 'text') panel.items.push({ id, kind: itemKind, text })
    else if (itemKind === 'csv_plot') {
      if (selected && csvX.trim() && yColumns.length)
        panel.items.push({
          id,
          kind: itemKind,
          source: selected,
          x_column: csvX.trim(),
          y_columns: yColumns,
        })
    } else if (itemKind === 'image' || itemKind === 'open_artifact') {
      if (selected) panel.items.push({ id, kind: itemKind, source: selected })
    } else panel.items.push({ id, kind: itemKind })
  }

  function moveItem(
    panel: DashboardPanel,
    item: DashboardItem,
    target: string
  ) {
    const destination = view.panels.find((panel) => panel.id === target)
    if (!destination || destination.id === panel.id) return
    destination.items.push({ ...item, id: crypto.randomUUID() })
    panel.items = panel.items.filter((entry) => entry.id !== item.id)
  }

  async function save() {
    if (saving) return
    capturePositions()
    if (
      Object.values(config.views).some(
        ({ name, panels }) =>
          !name.trim() || panels.some((panel) => !panel.items.length)
      )
    ) {
      error =
        'Name each dashboard and add an item to every panel before saving.'
      return
    }
    error = ''
    saving = true
    try {
      if (await onsave($state.snapshot(config))) dialog.close()
    } finally {
      saving = false
    }
  }

  async function submit(event: SubmitEvent) {
    event.preventDefault()
    if (
      editing ||
      !workflow ||
      pending ||
      !workflowService.operations.includes('submit')
    )
      return
    pending = true
    error = ''
    try {
      const result = await workflowService.submit(workflow)
      runId = result.run_id
      if (!runIds.includes(runId)) runIds = [runId, ...runIds]
    } catch (reason) {
      error = reason instanceof Error ? reason.message : String(reason)
    } finally {
      pending = false
    }
  }

  async function updateRun(operation: 'pause' | 'resume' | 'cancel') {
    if (pending || !runId || !workflowService.operations.includes(operation))
      return
    const id = runId
    pending = true
    try {
      if (
        operation === 'cancel' &&
        !(await confirmAction({
          title: 'Cancel run?',
          message: 'Cancel ' + id + '?',
          confirmText: 'Cancel run',
          cancelText: 'Keep running',
          confirmVariant: 'delete',
        }))
      )
        return
      await workflowService.updateRun(operation, id)
    } catch (reason) {
      error = reason instanceof Error ? reason.message : String(reason)
    } finally {
      pending = false
    }
  }
</script>

<dialog
  bind:this={dialog}
  onclose={close}
  oncancel={(event) => {
    if (saving) event.preventDefault()
  }}
  aria-labelledby="dashboard-title"
  onkeydown={(event) => event.stopPropagation()}
>
  <header>
    <div>
      <p>{editing ? 'Configure dashboard' : 'Workflow dashboard'}</p>
      <h1 id="dashboard-title">{title}</h1>
    </div>
    <div class="actions">
      {#if editing}
        <Button variant="action" onclick={save} disabled={saving}
          >Save dashboard</Button
        >
      {/if}
      <Button onclick={toggleMode} disabled={saving}>
        {editing ? 'Open dashboard' : 'Back to dashboard editor'}
      </Button>
      <Button onclick={() => dialog.close()} disabled={saving}
        >Back to editor</Button
      >
    </div>
  </header>

  <div class="toolbar">
    <label
      >Dashboard
      <select
        aria-label="Dashboard"
        value={viewId}
        disabled={saving}
        onchange={(e) => selectView(e.currentTarget.value)}
      >
        {#each Object.entries(config.views) as [id, layout] (id)}
          <option value={id}
            >{layout.name}{id === config.default_view
              ? ' · Default'
              : ''}</option
          >
        {/each}
      </select>
    </label>
    {#if editing}
      <Button onclick={addView} disabled={saving}>Add dashboard</Button>
      <Button
        onclick={() => (config.default_view = viewId)}
        disabled={saving || config.default_view === viewId}
        >Set as default</Button
      >
      <label
        >Name <input
          value={view?.name ?? ''}
          disabled={saving}
          oninput={(e) => (view.name = e.currentTarget.value)}
        /></label
      >
    {:else if runIds.length > 1}
      <label
        >Run
        <select bind:value={runId}>
          {#each runIds as id (id)}<option value={id}>{id}</option>{/each}
        </select>
      </label>
    {/if}
  </div>

  {#if error}<p class="board" role="alert">{error}</p>{/if}
  {#if editing}
    <aside aria-label="Dashboard palette">
      <Button onclick={addPanel} disabled={saving}>Add panel</Button>
      <label
        >Panel
        <select bind:value={panelId} disabled={saving}>
          {#each view?.panels ?? [] as panel (panel.id)}
            <option value={panel.id}>{panel.label ?? panel.id}</option>
          {/each}
        </select>
      </label>
      <label
        >Item type
        <select
          bind:value={itemKind}
          onchange={() => (artifactIndex = -1)}
          disabled={saving}
        >
          {#each Object.entries(itemLabels) as [kind, name] (kind)}<option
              value={kind}>{name}</option
            >{/each}
        </select>
      </label>
      {#if wantsSource}
        <label
          >Output
          <select
            aria-label="Artifact output"
            bind:value={artifactIndex}
            disabled={saving}
          >
            <option value={-1} disabled>Choose an output</option>
            {#each sources as entry, index (index)}<option value={index}
                >{entry.label}</option
              >{/each}
          </select>
        </label>
      {/if}
      {#if itemKind === 'text'}<label>Text <input bind:value={text} /></label
        >{/if}
      {#if itemKind === 'csv_plot'}
        <label>X column <input bind:value={csvX} /></label>
        <label
          >Y columns <input
            bind:value={csvY}
            placeholder="Column names separated by commas"
          /></label
        >
      {/if}
      <Button
        onclick={addItem}
        disabled={saving ||
          !panelId ||
          (wantsSource && artifactIndex < 0) ||
          (itemKind === 'csv_plot' && (!csvX.trim() || !yColumns.length))}
        >Add item</Button
      >
    </aside>
  {/if}
  <form class="board" onsubmit={submit}>
    {#if !view?.panels.length}<p>
        {editing
          ? 'Add a panel to arrange this dashboard.'
          : 'This dashboard has no panels.'}
      </p>{/if}
    <div
      class="grid-stack"
      class:editing
      bind:this={gridElement}
      bind:clientWidth={null, (width) => (narrow = (width ?? 0) <= 660)}
    >
      {#each view?.panels ?? [] as panel, index (JSON.stringify( [viewId, panel.id] ))}
        <section class="grid-stack-item" data-panel={panel.id}>
          <div class="grid-stack-item-content">
            <h2 class="panel-handle">{panel.label ?? 'Panel'}</h2>
            {#if editing}
              <div class="panel-actions">
                <label
                  >Panel title <input
                    value={panel.label ?? ''}
                    oninput={(e) =>
                      (panel.label = e.currentTarget.value || undefined)}
                  /></label
                >
                <Button
                  size="small"
                  onclick={() => movePanel(index, -1)}
                  disabled={index === 0}>Earlier</Button
                >
                <Button
                  size="small"
                  onclick={() => movePanel(index, 1)}
                  disabled={index + 1 === view.panels.length}>Later</Button
                >
                <Button size="small" onclick={() => removePanel(panel)}
                  >Remove panel</Button
                >
              </div>
            {/if}
            {#each panel.items as item (item.id)}
              <div class="dashboard-item">
                {#if editing}
                  <strong>{item.label ?? itemLabels[item.kind]}</strong>
                  {#if 'source' in item}<p>
                      {[...item.source.node_path, item.source.name].join(' / ')}
                    </p>{/if}
                  <div class="panel-actions">
                    {#if view.panels.length > 1}
                      <label
                        >Move item to
                        <select
                          value={panel.id}
                          onchange={(event) =>
                            moveItem(panel, item, event.currentTarget.value)}
                        >
                          {#each view.panels as destination (destination.id)}
                            <option value={destination.id}
                              >{destination.label ?? destination.id}</option
                            >
                          {/each}
                        </select>
                      </label>
                    {/if}
                    <Button
                      size="small"
                      onclick={() =>
                        (panel.items = panel.items.filter(
                          (entry) => entry.id !== item.id
                        ))}>Remove item</Button
                    >
                  </div>
                {:else if item.kind === 'inputs'}
                  {@render inputFields()}
                {:else if item.kind === 'run_controls'}
                  {#if workflowService.operations.includes('submit')}
                    <Button type="submit" variant="action" disabled={pending}
                      >{pending ? 'Working…' : 'Start run'}</Button
                    >
                  {/if}
                  {#if active && run?.scheduling && workflowService.operations.includes(schedulingOperation)}
                    <Button
                      disabled={pending || scheduling === 'resuming'}
                      onclick={() => updateRun(schedulingOperation)}
                      >{schedulingOperation === 'pause'
                        ? 'Pause'
                        : 'Resume'}</Button
                    >
                  {/if}
                  {#if active && workflowService.operations.includes('cancel')}
                    <Button
                      disabled={pending || run?.cancellation_requested}
                      onclick={() => updateRun('cancel')}>Cancel run</Button
                    >
                  {/if}
                {:else if item.kind === 'run_status'}
                  <div role="status">
                    {#if run}
                      <strong>{run.state}</strong>
                      <p><code>{run.run_id}</code></p>
                      {#if states.length}
                        <progress
                          value={finished}
                          max={states.length}
                          aria-label="Nodes finished"
                        ></progress>
                        <p>{finished} of {states.length} nodes finished</p>
                      {/if}
                      {#if run.error}<p>{run.error.message}</p>{/if}
                    {:else}<p>No run submitted from this dashboard.</p>{/if}
                  </div>
                {:else if item.kind === 'stages'}
                  {#if states.length}
                    <ul>
                      {#each states as node (node.qualified_id)}
                        <li>
                          <span
                            >{node.node_path?.join(' / ') ??
                              node.qualified_id}</span
                          ><strong>{node.state}</strong>
                        </li>
                      {/each}
                    </ul>
                  {:else}<p>
                      Stage statuses appear once the service reports them.
                    </p>{/if}
                {:else if item.kind === 'text'}
                  <p>{item.text}</p>
                {:else if shown && (item.kind === 'image' || item.kind === 'open_artifact')}
                  {#key runId}
                    <DashboardArtifact
                      source={item.source}
                      {runId}
                      {active}
                      label={item.label}
                      mode={item.kind === 'image' ? 'image' : 'open'}
                      {onopen}
                    />
                  {/key}
                {:else if shown && item.kind === 'csv_plot'}
                  {#key runId}
                    <DashboardArtifact
                      source={item.source}
                      {runId}
                      {active}
                      label={item.label}
                      mode="csv"
                      plot={{
                        xColumn: item.x_column,
                        yColumns: item.y_columns,
                      }}
                      {onopen}
                    />
                  {/key}
                {/if}
              </div>
            {/each}
          </div>
        </section>
      {/each}
    </div>
  </form>
</dialog>

{#snippet inputFields()}
  {#key workflow}
    {#each groups as group (group.key)}
      <fieldset disabled={pending}>
        <legend>{group.name}</legend>
        {#each group.fields as field (field.key)}
          <label>
            <span>{field.label}</span>
            {#if field.kind === 'boolean'}
              <input
                type="checkbox"
                checked={field.leaf.value === 'true'}
                onchange={(e) =>
                  (field.leaf.value = String(e.currentTarget.checked))}
              />
            {:else if field.kind === 'selection'}
              <select
                value={field.leaf.value}
                required
                onchange={(e) => (field.leaf.value = e.currentTarget.value)}
              >
                {#if !field.choices.includes(field.leaf.value)}<option
                    value=""
                    selected
                    disabled>Choose an option</option
                  >{/if}
                {#each field.choices as option (option)}<option value={option}
                    >{option}</option
                  >{/each}
              </select>
            {:else if field.kind === 'integer' || field.kind === 'number'}
              <input
                type="number"
                value={field.leaf.value}
                required
                step={field.kind === 'integer' ? 1 : 'any'}
                min={field.leaf.editor?.minimum}
                max={field.leaf.editor?.maximum}
                oninput={(e) => (field.leaf.value = e.currentTarget.value)}
              />
            {:else}
              <input
                type="text"
                value={field.leaf.value}
                oninput={(e) => (field.leaf.value = e.currentTarget.value)}
              />
            {/if}
          </label>
        {/each}
      </fieldset>
    {:else}<p>This workflow has no exposed inputs to edit here.</p>{/each}
  {/key}
{/snippet}

<style>
  dialog {
    box-sizing: border-box;
    inset: 0;
    width: 100vw;
    height: 100vh;
    max-width: none;
    max-height: none;
    margin: 0;
    border: 0;
    padding: clamp(1.25rem, 4vw, 3rem);
    color: var(--ternary-color);
    background: var(--surface-color);
  }
  header,
  .board,
  .toolbar,
  aside {
    max-width: 76rem;
    margin-inline: auto;
  }
  header,
  .toolbar,
  aside,
  .actions,
  .panel-actions {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 0.65rem;
  }
  header {
    justify-content: space-between;
    margin-bottom: 1rem;
  }
  header p,
  h1 {
    margin: 0;
  }
  h1 {
    font-size: clamp(1.5rem, 3vw, 2.4rem);
  }
  h2 {
    font-size: 1.15rem;
    margin: 0 0 0.8rem;
  }
  h1,
  h2,
  p,
  li {
    overflow-wrap: anywhere;
  }
  .toolbar,
  aside {
    margin-bottom: 0.65rem;
  }
  aside {
    padding: 0.65rem;
    background: var(--primary-color);
    border: 1px solid var(--border-color);
    border-radius: 0.6rem;
  }
  .grid-stack {
    border-radius: 0.7rem;
  }
  .grid-stack.editing {
    background-image: radial-gradient(var(--border-color) 1px, transparent 1px);
    background-size: 15px 15px;
  }
  .grid-stack-item-content {
    box-sizing: border-box;
    background: var(--primary-color);
    padding: 1.1rem;
    border: 1px solid var(--border-color);
    border-radius: 0.65rem;
    overflow: auto;
  }
  .editing .panel-handle {
    cursor: grab;
    padding-bottom: 0.5rem;
    border-bottom: 1px dashed var(--border-color-hover);
  }
  .dashboard-item {
    margin-block: 0.6rem;
  }
  .panel-actions {
    margin-block: 0.45rem;
  }
  fieldset {
    margin: 0 0 0.7rem;
    padding: 0;
    border: 0;
    min-width: 0;
  }
  legend {
    font-weight: 600;
    margin-bottom: 0.4rem;
  }
  label {
    display: inline-flex;
    align-items: center;
    gap: 0.5rem;
  }
  fieldset label {
    display: flex;
    justify-content: space-between;
    padding-block: 0.4rem;
  }
  select,
  input:not([type='checkbox']) {
    background: var(--primary-color);
    border: 1px solid var(--border-color);
    border-radius: 0.3rem;
    padding: 0.35rem;
    max-width: 100%;
    min-width: 0;
  }
  fieldset input:not([type='checkbox']),
  fieldset select {
    width: 52%;
    box-sizing: border-box;
  }
  progress {
    width: 100%;
  }
  ul {
    padding: 0;
    list-style: none;
  }
  li {
    display: flex;
    gap: 0.65rem;
    justify-content: space-between;
  }
</style>
