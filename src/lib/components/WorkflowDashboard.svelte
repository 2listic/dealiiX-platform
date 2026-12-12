<script lang="ts">
  import { onDestroy, tick } from 'svelte'
  import { GridStack } from 'gridstack'
  import 'gridstack/dist/gridstack.min.css'
  import {
    dashboardLayoutKey,
    defaultDashboardLayout,
    readDashboardLayout,
    type DashboardLayout,
  } from '../parameters/dashboardLayout'
  import type { WorkflowDocument } from '../types/executionService'
  import { workflowService } from '../stores/workflowService.svelte'
  import { dashboardFields } from '../parameters/dashboardFields'
  import Button from './layout/Button.svelte'

  let { onlayout }: { onlayout: (_layout: DashboardLayout) => void } = $props()
  let dialog: HTMLDialogElement
  let gridElement: HTMLDivElement
  let grid = $state.raw<GridStack | null>(null)
  let editing = $state(false)
  let narrow = $state(false)
  let workflow = $state.raw<WorkflowDocument>()
  let title = $state('')
  let runId = $state('')
  let pending = $state(false)
  let error = $state('')
  const groups = $derived(workflow ? dashboardFields(workflow) : [])
  const run = $derived(workflowService.getRun(runId))
  const states = $derived(Object.values(run?.nodes ?? {}))
  const finished = $derived(
    states.filter((node) =>
      ['succeeded', 'skipped', 'failed', 'cancelled'].includes(node.state)
    ).length
  )

  /** Open a fresh run draft for the current root workflow. */
  export async function open(source: WorkflowDocument, label: string) {
    // The symbol-keyed saved document carries signatures and extension metadata.
    // Only the editable graph needs a private copy.
    workflow = { ...source, workflow: structuredClone(source.workflow) }
    title = label
    error = ''
    const positions = readDashboardLayout(
      source.extensions?.[dashboardLayoutKey]
    )
    await tick()
    for (const { id, x, y, w, h } of positions) {
      const item = gridElement.querySelector<HTMLDivElement>(
        `[data-panel="${id}"]`
      )!
      item.setAttribute('gs-id', id)
      item.setAttribute('gs-min-w', item.dataset.minWidth ?? '3')
      item.setAttribute('gs-min-h', item.dataset.minHeight ?? '3')
      item.setAttribute('gs-x', String(x))
      item.setAttribute('gs-y', String(y))
      item.setAttribute('gs-w', String(w))
      item.setAttribute('gs-h', String(h))
    }
    dialog.showModal()
    grid = GridStack.init(
      {
        column: 12,
        cellHeight: 52,
        margin: 8,
        mode: 'float',
        staticGrid: true,
        handle: '.panel-handle',
        alwaysShowResizeHandle: true,
        columnOpts: { breakpoints: [{ w: 660, c: 1, layout: 'list' }] },
        maxRow: 200,
      },
      gridElement
    )
  }

  function closeGrid() {
    grid?.destroy(false)
    grid = null
    editing = false
  }

  onDestroy(closeGrid)

  function toggleLayout() {
    if (!grid) return
    if (editing) {
      onlayout(readDashboardLayout(grid.save(false, false, undefined, 12)))
    }
    editing = !editing
  }

  $effect(() => {
    grid?.setStatic(!editing || narrow)
  })

  function resetLayout() {
    grid?.load(defaultDashboardLayout(), false)
  }

  async function submit(event: SubmitEvent) {
    event.preventDefault()
    if (!workflow || pending || !workflowService.operations.includes('submit'))
      return
    pending = true
    error = ''
    try {
      const result = await workflowService.submit(workflow)
      runId = result.run_id
    } catch (reason) {
      error = reason instanceof Error ? reason.message : String(reason)
    } finally {
      pending = false
    }
  }
</script>

<dialog
  bind:this={dialog}
  onclose={closeGrid}
  aria-labelledby="dashboard-title"
  onkeydown={(event) => event.stopPropagation()}
>
  <header>
    <div>
      <p>Workflow dashboard</p>
      <h1 id="dashboard-title">{title}</h1>
    </div>
    <div class="actions">
      {#if editing}
        <Button onclick={resetLayout} disabled={narrow}>Reset layout</Button>
      {/if}
      <Button onclick={toggleLayout} disabled={narrow && !editing}
        >{editing ? 'Apply layout' : 'Edit layout'}</Button
      >
      <Button onclick={() => dialog.close()}>Back to editor</Button>
    </div>
  </header>
  <div class="board">
    {#if editing}
      <p class="instructions">
        {narrow
          ? 'Widen the window to move or resize panels.'
          : 'Drag a panel by its title or resize it from the lower-right corner. Apply the layout, then save the workflow from the editor.'}
      </p>
    {/if}
    <div
      class="grid-stack"
      class:editing
      bind:this={gridElement}
      bind:clientWidth={null, (width) => (narrow = (width ?? 0) <= 660)}
    >
      <div
        class="grid-stack-item"
        data-panel="inputs"
        data-min-width="4"
        data-min-height="4"
      >
        <div class="grid-stack-item-content">
          <h2 class="panel-handle">Run inputs</h2>
          <form onsubmit={submit}>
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
                          onchange={(event) =>
                            (field.leaf.value = String(
                              event.currentTarget.checked
                            ))}
                        />
                      {:else if field.kind === 'selection'}
                        <select
                          value={field.leaf.value}
                          required
                          onchange={(event) =>
                            (field.leaf.value = event.currentTarget.value)}
                        >
                          {#if !field.choices.includes(field.leaf.value)}
                            <option value="" selected disabled
                              >Choose an option</option
                            >
                          {/if}
                          {#each field.choices as option (option)}
                            <option value={option}>{option}</option>
                          {/each}
                        </select>
                      {:else if field.kind === 'integer' || field.kind === 'number'}
                        <input
                          type="number"
                          value={field.leaf.value}
                          required
                          step={field.kind === 'integer' ? 1 : 'any'}
                          min={field.leaf.editor?.minimum}
                          max={field.leaf.editor?.maximum}
                          oninput={(event) =>
                            (field.leaf.value = event.currentTarget.value)}
                        />
                      {:else}
                        <input
                          type="text"
                          value={field.leaf.value}
                          oninput={(event) =>
                            (field.leaf.value = event.currentTarget.value)}
                        />
                      {/if}
                    </label>
                  {/each}
                </fieldset>
              {:else}
                <p>This workflow has no exposed inputs to edit here.</p>
              {/each}
            {/key}
            {#if workflowService.operations.includes('submit')}
              <Button type="submit" variant="action" disabled={pending}
                >{pending ? 'Submitting…' : 'Start run'}</Button
              >
            {:else}
              <p>Workflow submission is unavailable on the current backend.</p>
            {/if}
            {#if error}<p role="alert">{error}</p>{/if}
          </form>
        </div>
      </div>
      <div
        class="grid-stack-item"
        data-panel="status"
        data-min-width="3"
        data-min-height="3"
      >
        <section class="grid-stack-item-content" aria-labelledby="run-heading">
          <h2 id="run-heading" class="panel-handle">Last dashboard run</h2>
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
            {:else}
              <p>No run submitted from this dashboard.</p>
            {/if}
          </div>
        </section>
      </div>
      <div
        class="grid-stack-item"
        data-panel="stages"
        data-min-width="3"
        data-min-height="3"
      >
        <section
          class="grid-stack-item-content"
          aria-labelledby="stages-heading"
        >
          <h2 id="stages-heading" class="panel-handle">Run stages</h2>
          {#if states.length}
            <ul class="stages">
              {#each states as node (node.qualified_id)}
                <li>
                  <span>{node.node_path?.join(' / ') ?? node.qualified_id}</span
                  ><strong>{node.state}</strong>
                </li>
              {/each}
            </ul>
          {:else}
            <p>Stage statuses appear once the service reports them.</p>
          {/if}
        </section>
      </div>
    </div>
  </div>
</dialog>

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
    padding: clamp(1.25rem, 5vw, 4rem);
    color: var(--ternary-color);
    background: var(--surface-color);
  }
  header,
  .board {
    max-width: 70rem;
    margin-inline: auto;
  }
  header {
    display: flex;
    justify-content: space-between;
    align-items: center;
    gap: 1rem;
    margin-bottom: 2rem;
  }
  header p {
    margin: 0 0 0.4rem;
  }
  h1,
  h2,
  p {
    overflow-wrap: anywhere;
  }
  h1,
  h2 {
    margin: 0;
  }
  h1 {
    font-size: clamp(1.5rem, 3vw, 2.4rem);
  }
  h2 {
    font-size: 1.15rem;
    margin-bottom: 1.2rem;
  }
  .actions {
    display: flex;
    flex-wrap: wrap;
    gap: 0.5rem;
  }
  .instructions {
    margin: 0 8px 1rem;
  }
  .grid-stack {
    border-radius: 0.75rem;
  }
  .grid-stack.editing {
    background-image: radial-gradient(var(--border-color) 1px, transparent 1px);
    background-size: 15px 15px;
  }
  .grid-stack-item-content {
    box-sizing: border-box;
    background: var(--primary-color);
    padding: 1.25rem;
    border: 1px solid var(--border-color);
    border-radius: 0.65rem;
    overflow: auto;
  }
  .editing .panel-handle {
    cursor: grab;
    padding-bottom: 0.6rem;
    border-bottom: 1px dashed var(--border-color-hover);
  }
  section p {
    margin-block: 0.6rem;
  }
  .stages {
    padding: 0;
    list-style: none;
  }
  .stages li {
    display: flex;
    gap: 0.8rem;
    justify-content: space-between;
    padding-block: 0.4rem;
    overflow-wrap: anywhere;
  }
  fieldset {
    margin: 0 0 1.25rem;
    padding: 0;
    border: 0;
    min-width: 0;
  }
  legend {
    font-weight: 600;
    margin-bottom: 0.5rem;
  }
  label {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 1rem;
    padding-block: 0.45rem;
  }
  label span {
    overflow-wrap: anywhere;
  }
  input:not([type='checkbox']),
  select {
    background: var(--primary-color);
    border: 1px solid var(--border-color);
    border-radius: 0.3rem;
    padding: 0.4rem;
    width: 52%;
    min-width: 0;
    box-sizing: border-box;
  }
  progress {
    width: 100%;
  }
  @media (max-width: 720px) {
    header {
      align-items: flex-start;
      flex-direction: column;
    }
  }
</style>
