import { _electron as electron, expect, test } from '@playwright/test'
import { mkdir, writeFile } from 'node:fs/promises'
import { dirname, resolve } from 'node:path'

test('edits the embedded ADAN56 parameters from inside a CORAL graph', async ({}, info) => {
  const profile = info.outputPath('backend.json')
  const graph = info.outputPath('adan56.network.json')
  await mkdir(dirname(profile), { recursive: true })
  await writeFile(
    profile,
    JSON.stringify({
      backend: { id: 'mock' },
      configuration: {
        Greeting: {
          value: 'hello',
          default_value: 'hello',
          documentation: '',
          pattern: '[Anything]',
          pattern_description: '[Anything]',
        },
      },
    })
  )
  const child = {
    backend: { id: 'coral', plugin: 'fixture' },
    workflow: {
      nodes: {
        0: {
          type: 'std::string',
          node_type: 'elementary_constructor',
          name: 'Application request',
          value: 'demo-controls',
          parameter_bindings: { exposures: [] },
          position: { x: 100, y: 100 },
        },
      },
      edges: {},
    },
  }
  await writeFile(
    graph,
    JSON.stringify({
      version: 1,
      backend: { id: 'mock' },
      workflow: {
        nodes: {
          0: {
            type: 'mock::Child',
            node_type: 'network',
            name: 'ADAN56',
            value: child,
            position: { x: 100, y: 100 },
          },
        },
        edges: {},
      },
    })
  )
  const app = await electron.launch({
    args: [process.cwd(), '--no-sandbox'],
    env: {
      ...process.env,
      E2E_TEST: '1',
      ELECTRON_USERDATA: info.outputPath('userdata'),
      DEALIIX_CONFIGURATION: profile,
      DEALIIX_BACKEND_COMMAND: JSON.stringify([
        process.execPath,
        resolve('test_files/protocol-mock/backend.cjs'),
      ]),
    },
  })
  try {
    const page = await app.firstWindow()
    await app.evaluate(({ dialog }, filePath) => {
      dialog.showOpenDialog = async () => ({
        canceled: false,
        filePaths: [filePath],
      })
    }, graph)
    await expect(page.getByTestId('sidebar-node').first()).toBeVisible()
    await page.getByTitle('Import / Export', { exact: true }).click()
    await page
      .getByRole('button', { name: 'Import Graph', exact: true })
      .click()
    await page
      .getByRole('group', { name: 'ADAN56', exact: true })
      .getByTitle('Open subnetwork')
      .click()
    await page
      .getByRole('button', { name: 'Open parameters', exact: true })
      .click()
    await expect(page.getByText('demo-controls', { exact: true })).toBeVisible()
    const step = page.getByRole('textbox', { name: 'Time step', exact: true })
    await expect(step).toHaveValue('0.001')
    for (const value of ['0.002', '0.003']) {
      await step.fill(value)
      await page.getByRole('button', { name: 'Save', exact: true }).click()
      await expect(page.getByRole('button', { name: 'Save', exact: true })).toBeEnabled()
      await page.getByRole('button', { name: 'Back to graph' }).click()
      await page.getByRole('button', { name: 'Open parameters', exact: true }).click()
      await expect(step).toHaveValue(value)
    }
  } finally {
    await app.close()
  }
})
