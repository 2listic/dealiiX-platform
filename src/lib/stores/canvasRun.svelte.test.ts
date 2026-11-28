import { afterEach, expect, it } from 'vitest'
import { canvasRunState } from './canvasRun.svelte'
import type { RunStatus, ValidationResult } from '../types/executionService'

const ready = {
  qualified_id: '11',
  state: 'succeeded',
} as const
const validated: ValidationResult = { valid: true, nodes: { 11: ready } }
const run: RunStatus = {
  run_id: 'run-original',
  state: 'succeeded',
  nodes: { 11: ready },
}

afterEach(() => canvasRunState.clear())

it('keeps green validation states while submitting the same workflow', async () => {
  const displayed = () =>
    canvasRunState.node(
      1,
      '11',
      () => undefined,
      () => false
    )
  await canvasRunState.track(1, 'workflow', 'validate', async () => validated)

  const matching = canvasRunState.track(
    1,
    'workflow',
    'submit',
    async () => run
  )
  expect(displayed()).toEqual(ready)
  await matching

  await canvasRunState.track(1, 'workflow', 'validate', async () => validated)
  const edited = canvasRunState.track(
    1,
    'edited workflow',
    'submit',
    async () => run
  )
  expect(displayed()).toBeUndefined()
  await edited
})

it('attaches a replay only to the workflow used by its original run', async () => {
  await canvasRunState.track(1, 'workflow', 'submit', async () => run)
  expect(
    canvasRunState.adoptReplay(1, 'workflow', run.run_id, 'run-replay')
  ).toBe(true)
  expect(canvasRunState.runId(1)).toBe('run-replay')

  expect(
    canvasRunState.adoptReplay(
      1,
      'workflow with new CORAL inputs',
      'run-replay',
      'run-next'
    )
  ).toBe(false)
  expect(canvasRunState.runId(1)).toBeUndefined()
})
