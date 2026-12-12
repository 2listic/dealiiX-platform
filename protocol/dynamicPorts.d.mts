import type {
  GroupPortDirection,
  InstanceFilePort,
} from '../src/lib/types/nodeTypes'

export function instanceFileName(entry: InstanceFilePort): string
export function instancePortId(
  entry: InstanceFilePort,
  direction: GroupPortDirection,
  index: number
): string
export function explicitFilePorts(
  entries: InstanceFilePort[],
  direction: GroupPortDirection
): InstanceFilePort[]
