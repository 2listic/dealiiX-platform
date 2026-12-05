<!--
  The body of a parameter-file node: the file path, read-only, with the
  node's own handles and the Unmark button, then one row per exposed
  parameter, grouped by section. Each row holds its handles, so a handle sits
  next to the parameter it stands for. To point the node at another file,
  unmark it, edit the value and mark it again.
-->
<script lang="ts">
  import { Position } from '@xyflow/svelte'
  import GroupPortHandle from './GroupPortHandle.svelte'
  import UnmarkIcon from '../icons/UnmarkIcon.svelte'
  import type { StandardNodeDefinition } from '../../types/nodeTypes'
  import { confirmUnmarkParameterFile } from '../../parameters/parameterNodeActions'
  import { parameterHandle } from '../../graph/handleIds'
  import {
    groupExposuresBySection,
    nodeParameterExposures,
    parameterPathLabel,
    parameterPortCoralType,
  } from '../../parameters/parameterPorts'

  let {
    id,
    data,
    inlineConfiguration = false,
  }: {
    /** Id of the node. */
    id: string
    /** The node's data; it carries `parameter_bindings`. */
    data: StandardNodeDefinition
    inlineConfiguration?: boolean
  } = $props()

  let exposures = $derived(nodeParameterExposures(data))
  let sections = $derived(groupExposuresBySection(exposures))
  const displayPath = (path: string[]) =>
    data.workflow_inputs && path[0] === '$workflow'
      ? [`Child node ${path[1]}`, ...path.slice(2)]
      : path
</script>

{#if !inlineConfiguration}
  <div class="row path-row">
    {#each data.inputs as i, index (i)}
      <GroupPortHandle nodeId={id} id={`input-${index}`} type="target"
        position={Position.Left} portType={data.arguments[i]?.type ?? ''} />
    {/each}
    <input
      type="text"
      class="path"
      value={data.parameter_resource ?? data.value}
      title={data.parameter_resource ?? data.value}
      aria-label="Parameter resource"
      disabled
    />
    <button
      class="unmark"
      title="Remove parameter binding"
      aria-label="Remove parameter binding"
      onclick={() => confirmUnmarkParameterFile(id)}
    >
      <UnmarkIcon width="20px" height="20px" />
    </button>
    {#each data.outputs as o, index (o)}
      <GroupPortHandle nodeId={id} id={`output-${index}`} type="source"
        position={Position.Right} portType={data.arguments[o]?.type ?? data.output_type ?? data.type} />
    {/each}
  </div>
{/if}

{#if exposures.length === 0}
  <div class="hint">Open the parameters to expose entries as ports.</div>
{/if}

{#each sections as group (JSON.stringify(group.section))}
  {#if group.section.length > 0}
    <div class="section">{parameterPathLabel(displayPath(group.section))}</div>
  {/if}
  {#each group.exposures as exposure (JSON.stringify(exposure.path))}
    <div class="row" title={parameterPathLabel(displayPath(exposure.path))}>
      {#if exposure.input}
        <GroupPortHandle
          nodeId={id}
          id={parameterHandle('input', exposure.path)}
          type="target"
          position={Position.Left}
          className="parameter-handle"
          portType={parameterPortCoralType(exposure.type)}
        />
      {/if}
      <span class="entry">{exposure.path.at(-1)}</span>
      <span class="entry-type">{parameterPortCoralType(exposure.type)}</span>
      {#if exposure.output}
        <GroupPortHandle
          nodeId={id}
          id={parameterHandle('output', exposure.path)}
          type="source"
          position={Position.Right}
          className="parameter-handle"
          portType={parameterPortCoralType(exposure.type)}
        />
      {/if}
    </div>
  {/each}
{/each}

<style>
  :global(.parameter-handle) {
    background: var(--button-action-bg);
    border-color: var(--button-action-hover);
  }

  /* Rows span the node's padding (15px) and border (2px), so a handle,
     placed at the row's edge, sits on the node border like any other. */
  .row {
    position: relative;
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 0.75rem;
    margin: 0 -17px;
    padding: 0.2rem 17px;
    font-size: 0.8rem;
  }

  .path-row {
    gap: 0.4rem;
    margin-bottom: 0.25rem;
  }

  .path {
    flex: 1;
    min-width: 0;
    padding: 0.2rem 0.4rem;
    border: 1px solid var(--border-color);
    border-radius: 4px;
    background-color: var(--secondary-color);
    color: inherit;
    font-size: 1rem;
    text-overflow: ellipsis;
    opacity: 0.8;
  }

  .unmark {
    cursor: pointer;
    display: flex;
    padding: 1px;
    border: 1px solid var(--border-color);
    border-radius: 3px;
    background-color: var(--secondary-color);
  }

  .unmark:hover {
    border-color: var(--border-color-hover);
  }

  .hint {
    font-size: 0.75rem;
    opacity: 0.7;
  }

  .section {
    margin-top: 0.4rem;
    padding-top: 0.25rem;
    border-top: 1px solid var(--border-color);
    font-size: 0.75rem;
    opacity: 0.7;
  }

  .entry {
    font-weight: bold;
  }

  .entry-type {
    font-family: monospace;
    font-size: smaller;
  }
</style>
