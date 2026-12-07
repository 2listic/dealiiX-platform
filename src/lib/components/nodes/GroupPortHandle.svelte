<script lang="ts">
  import { Handle, Position } from '@xyflow/svelte'
  import {
    directionFor,
    getGroupExposure,
    groupPortKey,
    setGroupExposure,
  } from '../../graph/groupExposure'
  import { edgeHandle } from '../../graph/handleIds'
  import { isShareableGroupOutput, portId } from '../../graph/networkNode'
  import { getEdges, getNodes, setNodes } from '../../stores/nodes.svelte'
  import {
    graphHistoryState,
    graphStackState,
  } from '../../stores/graphStack.svelte'
  import type { NodeDefinitions } from '../../types/nodeTypes'

  let {
    nodeId,
    id,
    type,
    position,
    portType,
    className,
  }: {
    nodeId: string
    id: string
    type: 'source' | 'target'
    position: Position
    portType: string
    className?: string
  } = $props()

  const context = $derived(graphStackState.getTopContext())
  const node = $derived(getNodes().find((item) => item.id === nodeId))
  const nodeData = $derived(node?.data as NodeDefinitions | undefined)
  const stableId = $derived(nodeData && portId(nodeData, directionFor(id), id))
  const locked = $derived(
    node && context?.lockedGroupPorts?.[groupPortKey(node, id)]
  )
  const connected = $derived(
    context?.explicitGroup &&
      getEdges().some(
        (edge) => edge[type] === nodeId && edgeHandle(edge, type) === id
      )
  )
  const blockedByInternalEdge = $derived(
    connected && nodeData && !isShareableGroupOutput(nodeData, id)
  )
  const reason = $derived(
    locked !== undefined
      ? 'Already connected or exposed on the parent canvas.'
      : blockedByInternalEdge
        ? 'A port connected inside this group cannot also be exposed.'
        : undefined
  )
  const exposed = $derived(
    Boolean(node && !blockedByInternalEdge && getGroupExposure(node, id) !== undefined)
  )

  function toggle(event: MouseEvent | KeyboardEvent) {
    if (!context?.explicitGroup) return
    event.stopPropagation()
    event.preventDefault()
    if (!node || !nodeData || !stableId || reason) return
    graphHistoryState.checkpoint()
    const externalId = JSON.stringify([nodeData.stable_id ?? nodeId, stableId])
    setNodes(
      getNodes().map((item) =>
        item.id === nodeId
          ? setGroupExposure(item, id, exposed ? undefined : externalId)
          : item
      )
    )
  }
</script>

<Handle
  {id}
  {type}
  {position}
  class={[
    className,
    context?.explicitGroup &&
      (exposed ? 'group-port-exposed' : 'group-port-internal'),
  ]}
  title={context?.explicitGroup
    ? [
        exposed ? 'Exposed on group' : 'Internal port',
        `ID: ${stableId ?? id}`,
        `Type: ${portType}`,
        reason ?? 'Double-click to change exposure.',
      ].join('\n')
    : undefined}
  aria-label={context?.explicitGroup
    ? `${exposed ? 'Exposed' : 'Internal'} port ${stableId ?? id}, ${portType}`
    : undefined}
  tabindex={context?.explicitGroup ? 0 : undefined}
  ondblclick={toggle}
  onkeydown={(event) => {
    if (event.key === 'Enter' || event.key === ' ') toggle(event)
  }}
/>

<style>
  :global(.svelte-flow__handle.group-port-exposed),
  :global(.svelte-flow__handle.group-port-internal) {
    pointer-events: auto;
  }

  :global(.svelte-flow__handle.group-port-exposed) {
    width: 15px;
    height: 15px;
    border-radius: 50%;
    background: #188445;
  }
  :global(.svelte-flow__handle.group-port-internal) {
    width: 8px;
    height: 8px;
    border-radius: 50%;
    background: #171717;
  }
</style>
