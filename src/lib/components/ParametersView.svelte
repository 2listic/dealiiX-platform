<script lang="ts">
  import Button from './layout/Button.svelte'
  import ToggleSwitch from './layout/ToggleSwitch.svelte'
  import Modal, { getModal } from './layout/Modal.svelte'
  import { toastState } from '../stores/toastsStore.svelte'
  import { confirmAction } from '../stores/confirmation.svelte'
  import type { ParameterTree } from '../types/parameterTypes'
  import type { ParameterExposure } from '../types/nodeTypes'
  import {
    isExtraNode,
    isParameterLeaf,
    isParameterTree,
    markAsExtra,
  } from '../parameters/parameterFileFormat'
  import {
    findParameterExposure,
    parameterPortType,
  } from '../parameters/parameterPorts'

  interface Props {
    /** Tree to edit, owned by the host. */
    parameters: ParameterTree
    readOnly?: boolean
    /** Replaces the tree after structural edits (duplicate, delete). */
    onChange: (_parameters: ParameterTree) => void
    /** Reports a leaf value edited in place, which `onChange` does not see. */
    onEdit: () => void
    /** Frontend-only parameter port exposure state. */
    exposures?: ParameterExposure[]
    /** Called when a parameter input/output switch changes; false keeps the old state. */
    onExposureChange?: (
      _exposures: ParameterExposure[]
    ) => boolean | Promise<boolean>
  }

  let {
    parameters,
    readOnly = false,
    onChange,
    onEdit,
    exposures = [],
    onExposureChange,
  }: Props = $props()

  const setParameters = (next: ParameterTree) => onChange(next)

  const markEdited = () => onEdit()

  const exposureAt = (path: string[]) => findParameterExposure(exposures, path)

  const setExposure = (
    path: string[],
    leaf: { pattern_description: string },
    direction: 'input' | 'output',
    enabled: boolean
  ) => {
    const current = exposureAt(path)
    const next = exposures
      .filter(
        (exposure) =>
          exposure.path.length !== path.length ||
          !exposure.path.every((segment, index) => segment === path[index])
      )
      .map((exposure) => ({ ...exposure, path: [...exposure.path] }))

    const updated: ParameterExposure = {
      path: [...path],
      type: current?.type ?? parameterPortType(leaf.pattern_description),
      input: current?.input ?? false,
      output: current?.output ?? false,
    }
    updated[direction] = enabled
    if (updated.input || updated.output) next.push(updated)
    return onExposureChange?.(next) ?? true
  }

  // A declined change leaves `exposures` as it was, so `checked` does not
  // change and Svelte would not reset the box the user just clicked.
  const toggleExposure = async (
    event: Event,
    path: string[],
    leaf: { pattern_description: string },
    direction: 'input' | 'output'
  ) => {
    const box = event.target as HTMLInputElement
    if (!(await setExposure(path, leaf, direction, box.checked))) {
      box.checked = !box.checked
    }
  }
  let duplicateModalName = $state('')
  let duplicateModalKey = ''
  let duplicateModalPath: string[] = []
  const duplicateSectionModalId = 'duplicate-parameters-section-modal'

  // Action: sets open once on mount, then lets the browser own the state.
  // No update() → Svelte never re-applies this on re-renders, so user-opened
  // sections stay open when the tree is mutated (e.g. after a duplication).
  function setInitialOpen(node: HTMLDetailsElement, open: boolean) {
    node.open = open
  }

  /**
   * Returns the subtree at `path`, or null if any segment is missing or a leaf.
   * `path` points to the PARENT — the node itself is `getTreeAtPath(root, path)[key]`.
   * @param root - The root of the tree to navigate.
   * @param path - Array of keys from the root to the target's parent.
   */
  function getTreeAtPath(
    root: ParameterTree,
    path: string[]
  ): ParameterTree | null {
    let current: ParameterTree = root
    for (const segment of path) {
      const next = current[segment]
      if (!isParameterTree(next)) {
        return null
      }
      current = next
    }
    return current
  }

  /**
   * Opens the duplicate modal pre-filled with a suggested name.
   * The path/key split is intentional: mutation requires a handle to the parent
   * (to insert a sibling), not to the node itself.
   * @param path - Path to the parent tree, e.g. `["Geometry"]` for a section inside Geometry.
   * @param key  - Name of the section within its parent, e.g. `"Mesh"`.
   */
  function duplicateSection(path: string[], key: string) {
    if (!parameters) return

    const suggestedName = `${key}_copy`
    duplicateModalPath = path
    duplicateModalKey = key
    duplicateModalName = suggestedName
    getModal(duplicateSectionModalId)?.open()
  }

  /**
   * Commits the duplication after the user confirms the name in the modal.
   */
  function confirmDuplicateSection() {
    if (!parameters || !duplicateModalKey) return

    // Deep-clone so intermediate mutations don't touch the live reactive store.
    const nextParameters = $state.snapshot(parameters) as ParameterTree
    // parentTree is a reference into nextParameters — mutations propagate back via JS reference semantics.
    const parentTree = getTreeAtPath(nextParameters, duplicateModalPath)
    const sourceNode = parentTree?.[duplicateModalKey]
    if (!parentTree || !isParameterTree(sourceNode)) {
      toastState.add({
        message: `Section ${duplicateModalKey} could not be duplicated`,
        type: 'error',
      })
      return
    }

    const newName = duplicateModalName.trim()
    if (!newName) {
      return
    }
    if (newName in parentTree) {
      toastState.add({
        message: `A section named ${newName} already exists`,
        type: 'error',
      })
      return
    }

    // mutation here propagates back to nextParameters.
    parentTree[newName] = markAsExtra(sourceNode) as ParameterTree
    // only this final assignment triggers Svelte reactivity.
    setParameters(nextParameters)
    toastState.add({
      message: `Section ${duplicateModalKey} duplicated as ${newName}`,
      type: 'success',
    })
    getModal(duplicateSectionModalId)?.close()
  }

  function resetDuplicateSectionModal() {
    duplicateModalName = ''
    duplicateModalKey = ''
    duplicateModalPath = []
  }

  /**
   * Deletes an extra node (section or leaf) after user confirmation.
   * Only nodes marked __extra are deletable; template nodes are read-only.
   * @param path - Path to the parent tree.
   * @param key  - Key of the node to delete within its parent.
   */
  async function deleteExtraNode(path: string[], key: string) {
    if (!parameters) return
    if (
      !(await confirmAction({
        message: `Delete "${key}"? This cannot be undone.`,
        confirmText: 'Delete',
        confirmVariant: 'delete',
      }))
    ) {
      return
    }
    // Deep-clone so intermediate mutations don't touch the live reactive store.
    const next = $state.snapshot(parameters) as ParameterTree
    // parent is a reference into next — mutations propagate back via JS reference semantics.
    const parent = getTreeAtPath(next, path)
    if (!parent) return
    // mutation here propagates back to next.
    delete parent[key]
    // only this final assignment triggers Svelte reactivity.
    setParameters(next)
    toastState.add({ message: `${key} removed`, type: 'success' })
  }

  function parsePatternType(
    desc: string
  ): 'bool' | 'selection' | 'number' | 'text' {
    if (desc === '[Bool]') return 'bool'
    if (desc.startsWith('[Selection')) return 'selection'
    if (desc.startsWith('[Integer') || desc.startsWith('[Double'))
      return 'number'
    return 'text'
  }

  function getSelectionOptions(desc: string): string[] {
    const match = desc.match(/\[Selection\s+(.*?)\]/)
    if (!match) return []
    return splitChoices(match[1])
  }

  function splitChoices(text: string): string[] {
    return [
      ...new Set(
        text
          .split('|')
          .map((value) => value.trim())
          .filter(Boolean)
      ),
    ]
  }
</script>

<div class="parameters-view">
  <div class="tree">
    {#snippet exposureHeader(secondColumn: boolean)}
      <div class="exposure-header" class:second-column={secondColumn}>
        <div class="exposure-switches" aria-hidden="true">
          <span>Input</span>
          <span>Output</span>
        </div>
      </div>
    {/snippet}

    {#snippet renderTree(tree: ParameterTree, depth: number, path: string[])}
      {@const entries = Object.entries(tree).filter(
        ([key]) => key !== '__extra'
      )}
      {@const leafKeys = entries
        .filter(([, node]) => isParameterLeaf(node))
        .map(([key]) => key)}
      {#each entries as [key, val] (key)}
        {#if isParameterLeaf(val)}
          {@const inputType = val.selection_options
            ? 'selection'
            : parsePatternType(val.pattern_description)}
          {@const optionsLeaf = val.selection_options
            ? tree[val.selection_options]
            : undefined}
          {@const options = val.selection_options
            ? splitChoices(
                isParameterLeaf(optionsLeaf) ? optionsLeaf.value : ''
              )
            : getSelectionOptions(val.pattern_description)}
          {@const exposure = exposureAt([...path, key])}
          <!-- Column headers before a level's first leaf. Inside a section the
               leaves can form two grid columns (≥900px), each needing its own. -->
          {#if onExposureChange && key === leafKeys[0]}
            {@render exposureHeader(false)}
            {#if depth > 0 && leafKeys.length > 1}
              {@render exposureHeader(true)}
            {/if}
          {/if}
          <div class="param-leaf">
            {#if val.documentation}
              <span
                class="param-doc"
                class:extra={val.__extra}
                title={val.documentation}>i</span
              >
            {/if}
            <label title={val.documentation || undefined}>
              <span class="param-name" class:extra={val.__extra}>{key}</span>
              {#if inputType === 'bool'}
                <input
                  type="checkbox"
                  checked={val.value === 'true'}
                  disabled={readOnly || Boolean(exposure?.input)}
                  onchange={(e) => {
                    val.value = (e.target as HTMLInputElement).checked
                      ? 'true'
                      : 'false'
                    markEdited()
                  }}
                />
              {:else if inputType === 'selection'}
                <select
                  value={val.value}
                  disabled={readOnly || Boolean(exposure?.input)}
                  onchange={(e) => {
                    val.value = (e.target as HTMLSelectElement).value
                    markEdited()
                  }}
                >
                  {#if val.selection_options && !options.includes(val.value)}
                    <option value={val.value} disabled>Choose an option</option>
                  {/if}
                  {#each options as opt (opt)}
                    <option value={opt}>{opt}</option>
                  {/each}
                </select>
              {:else if inputType === 'number'}
                <input
                  type="number"
                  value={val.value}
                  disabled={readOnly || Boolean(exposure?.input)}
                  step={val.pattern_description.startsWith('[Integer')
                    ? '1'
                    : 'any'}
                  onchange={(e) => {
                    val.value = (e.target as HTMLInputElement).value
                    markEdited()
                  }}
                />
              {:else}
                <input
                  type="text"
                  value={val.value}
                  disabled={readOnly || Boolean(exposure?.input)}
                  onchange={(e) => {
                    val.value = (e.target as HTMLInputElement).value
                    markEdited()
                  }}
                />
              {/if}
            </label>
            {#if onExposureChange}
              <div class="exposure-switches">
                <ToggleSwitch
                  size="small"
                  ariaLabel={`Expose ${key} as input`}
                  title={`Expose ${key} as a graph input`}
                  checked={exposure?.input ?? false}
                  onchange={(event) =>
                    toggleExposure(event, [...path, key], val, 'input')}
                />
                <ToggleSwitch
                  size="small"
                  ariaLabel={`Expose ${key} as output`}
                  title={`Expose ${key} as a graph output`}
                  checked={exposure?.output ?? false}
                  onchange={(event) =>
                    toggleExposure(event, [...path, key], val, 'output')}
                />
              </div>
            {/if}
          </div>
        {:else}
          <details use:setInitialOpen={depth < 1}>
            <summary class:extra={isExtraNode(val)}>
              {key}
              <button
                type="button"
                class="duplicate-btn" disabled={readOnly}
                title="Duplicate section"
                onclick={(e) => {
                  e.stopPropagation()
                  duplicateSection(path, key)
                }}>⧉ Copy</button
              >
              {#if isExtraNode(val)}
                <button
                  type="button"
                  class="delete-btn" disabled={readOnly}
                  title="Delete section"
                  onclick={(e) => {
                    e.stopPropagation()
                    deleteExtraNode(path, key)
                  }}>× Delete</button
                >
              {/if}
            </summary>
            <div class="section-content">
              {@render renderTree(val as ParameterTree, depth + 1, [
                ...path,
                key,
              ])}
            </div>
          </details>
        {/if}
      {/each}
    {/snippet}

    {@render renderTree(parameters, 0, [])}
  </div>
</div>

<Modal
  id={duplicateSectionModalId}
  size="sm"
  onClose={resetDuplicateSectionModal}
>
  <div class="duplicate-modal">
    <h2>Duplicate Section</h2>
    <label class="duplicate-field">
      <span>New section name</span>
      <input
        type="text"
        class="duplicate-input"
        bind:value={duplicateModalName}
        placeholder="section_copy"
      />
    </label>
    <div class="duplicate-actions">
      <Button onclick={() => getModal(duplicateSectionModalId)?.close()}
        >Cancel</Button
      >
      <Button
        variant="action"
        onclick={confirmDuplicateSection}
        disabled={!duplicateModalName.trim()}
      >
        Duplicate
      </Button>
    </div>
  </div>
</Modal>

<style>
  .parameters-view {
    width: 100%;
    height: 100%;
    background-color: var(--background-color);
    overflow-y: auto;
    color: var(--ternary-color);
  }

  .tree {
    padding: 7rem 2rem 2rem 1rem;
  }

  details {
    margin: 0.25rem 0;
  }

  summary {
    display: flex;
    align-items: center;
    gap: 0.4rem;
    cursor: pointer;
    font-weight: 600;
    padding: 0.4rem 0.25rem;
    border-radius: 3px;
    user-select: none;
    list-style: none;
  }

  /* Chrome/Safari render their own disclosure triangle on <summary> by default.
     list-style:none (above) removes it in Firefox; this removes it in WebKit. */
  summary::-webkit-details-marker {
    display: none;
  }

  /* ::before inserts a virtual first child with no HTML node.
     Because summary is a flex container, it becomes the leftmost flex item. */
  summary::before {
    content: '▸';
    flex: 0 0 auto;
    width: 1rem;
    text-align: center;
  }

  /* details[open] matches when the browser has set the open attribute.
     The > child combinator ensures we only target the direct summary, not nested ones. */
  details[open] > summary::before {
    content: '▾';
  }

  summary:hover {
    background: var(--background-color-secondary);
  }

  .duplicate-btn {
    margin-left: auto;
    opacity: 0;
    border: 1px solid transparent;
    background: transparent;
    color: inherit;
    cursor: pointer;
    font-size: 0.9rem;
    padding: 0.3rem 0.4rem;
    border-radius: 4px;
    flex: 0 0 auto;
  }

  summary:hover .duplicate-btn {
    opacity: 1;
  }

  summary:hover .duplicate-btn:hover {
    border-color: var(--ternary-color);
  }

  .delete-btn {
    opacity: 0;
    border: 1px solid transparent;
    background: transparent;
    color: inherit;
    cursor: pointer;
    font-size: 0.9rem;
    padding: 0.3rem 0.4rem;
    border-radius: 4px;
    flex: 0 0 auto;
  }

  summary:hover .delete-btn {
    opacity: 1;
  }

  summary:hover .delete-btn:hover {
    border-color: var(--ternary-color);
  }

  .section-content {
    padding-left: 1rem;
    border-left: 1px solid var(--xy-edge-stroke, #333);
    margin-left: 0.5rem;
  }

  summary.extra,
  .param-name.extra,
  .param-doc.extra {
    color: var(--link-color);
  }

  @media (min-width: 900px) {
    /* only apply when viewport is ≥ 900px */
    .section-content {
      display: grid;
      grid-template-columns: 1fr 1fr; /* two equal-width columns */
      column-gap: 2.5rem;
    }

    /* :global() needed because <details> rendered inside a snippet */
    .section-content :global(details) {
      grid-column: 1 / -1; /* span both columns so a section never splits across them */
    }
  }

  .param-leaf {
    display: flex;
    align-items: center;
    gap: 0.5rem;
    padding: 0.25rem 0.25rem;
  }

  .param-leaf label {
    display: flex;
    align-items: center;
    gap: 0.5rem;
    flex: 1;
    min-width: 0;
  }

  /* Two fixed-width columns at the right edge of the row; the header uses the
     same box, so its labels sit over the switches. */
  .exposure-switches {
    display: grid;
    grid-template-columns: repeat(2, 3rem);
    justify-items: center;
    align-items: center;
    flex: 0 0 auto;
    font-size: 0.7rem;
  }

  .exposure-header {
    display: flex;
    justify-content: flex-end;
    padding: 0.25rem 0.25rem 0;
    opacity: 0.7;
  }

  /* One column below 900px, so only the first header is needed there. */
  .exposure-header.second-column {
    display: none;
  }

  @media (min-width: 900px) {
    .exposure-header.second-column {
      display: flex;
    }
  }

  .param-leaf input:disabled,
  .param-leaf select:disabled {
    opacity: 0.5;
    cursor: not-allowed;
  }

  .param-name {
    flex: 1 1 50%;
    font-size: 0.85rem;
  }

  .param-leaf input[type='text'],
  .param-leaf input[type='number'],
  .param-leaf select {
    flex: 1 1 50%;
    padding: 0.25rem 0.4rem;
    background: var(--primary-color);
    color: var(--ternary-color);
    border: 1px solid var(--xy-edge-stroke, #555);
    border-radius: 3px;
    font-size: 0.85rem;
    min-width: 0;
  }

  .param-leaf input[type='checkbox'] {
    width: 1rem;
    height: 1rem;
    margin-left: auto;
  }

  .param-doc {
    flex: 0 0 auto;
    width: 1.2rem;
    height: 1.2rem;
    display: flex;
    align-items: center;
    justify-content: center;
    border-radius: 50%;
    background: var(--primary-color);
    border: 1px solid var(--xy-edge-stroke, #555);
    font-size: 0.7rem;
    /* cursor: help; */
  }

  .duplicate-modal {
    padding: 1rem;
    display: flex;
    flex-direction: column;
    gap: 1rem;
  }

  .duplicate-modal h2 {
    margin: 0;
    text-align: center;
  }

  .duplicate-field {
    display: flex;
    flex-direction: column;
    gap: 0.5rem;
    font-weight: 600;
  }

  .duplicate-input {
    padding: 0.6rem 0.75rem;
    border: 1px solid var(--ternary-color);
    border-radius: 8px;
    background: var(--secondary-color);
    font: inherit;
  }

  .duplicate-actions {
    display: flex;
    justify-content: center;
    gap: 1rem;
  }
</style>
