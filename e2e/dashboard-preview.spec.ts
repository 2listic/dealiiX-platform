import { _electron as electron, expect, test } from '@playwright/test'
import { copyFile, mkdir, readFile } from 'node:fs/promises'
import { dirname, join, resolve } from 'node:path'

test('saves a named dashboard and updates a nested PNG and CSV while the executor runs', async ({}, info) => {
  const file = info.outputPath('dashboard-preview.json')
  const runs = info.outputPath('runs')
  await mkdir(dirname(file), { recursive: true })
  await copyFile(resolve('examples/workflows/dashboard-preview.json'), file)
  const original = await readFile(file, 'utf8')

  const app = await electron.launch({
    args: [process.cwd(), '--no-sandbox'],
    env: {
      ...process.env,
      E2E_TEST: '1',
      ELECTRON_USERDATA: info.outputPath('userdata'),
      DEALIIX_CONFIGURATION: '',
      DEALIIX_BACKEND_COMMAND: JSON.stringify([
        process.execPath,
        resolve('test_files/dashboard-preview/backend.cjs'),
        runs,
      ]),
    },
  })
  try {
    const page = await app.firstWindow()
    await expect(page.getByTestId('sidebar-node').first()).toBeVisible()
    await app.evaluate(({ dialog }, file) => {
      dialog.showOpenDialog = async () => ({
        canceled: false,
        filePaths: [file],
      })
    }, file)
    const importWorkflow = async () => {
      await page.getByTitle('Import / Export', { exact: true }).click()
      await page
        .getByRole('button', { name: 'Import Graph', exact: true })
        .click()
      await expect(page.getByText('Circulation', { exact: true })).toBeVisible()
    }
    const open = async (label: 'Open' | 'Configure') => {
      await page.getByTitle('Dashboard', { exact: true }).click()
      await page
        .getByRole('menu')
        .getByRole('button', { name: label, exact: true })
        .click()
    }

    await importWorkflow()
    await open('Configure')
    const dashboard = page.getByRole('dialog', {
      name: 'dashboard-preview.json',
    })
    await dashboard.getByRole('button', { name: 'Add dashboard' }).click()
    await dashboard
      .getByRole('textbox', { name: 'Name', exact: true })
      .fill('Live preview')
    const addPanel = dashboard.getByRole('button', { name: 'Add panel' })
    const items = dashboard.getByLabel('Item type')
    const add = dashboard.getByRole('button', { name: 'Add item' })
    await addPanel.click()
    await dashboard.getByLabel('Panel title').first().fill('Run')
    await items.selectOption('run_controls')
    await add.click()
    await items.selectOption('run_status')
    await add.click()
    await addPanel.click()
    await dashboard.getByLabel('Panel title').last().fill('Simulation preview')
    await items.selectOption('image')
    const output = dashboard.getByLabel('Artifact output', { exact: true })
    await output.selectOption({
      label: 'Circulation / Local preview writer / preview.png',
    })
    await add.click()
    await items.selectOption('csv_plot')
    await output.selectOption({
      label: 'Circulation / Local preview writer / pressure.csv',
    })
    await dashboard.getByRole('textbox', { name: 'X column' }).fill('time')
    await dashboard
      .getByRole('textbox', { name: 'Y columns' })
      .fill('inlet_pressure, outlet_pressure')
    await add.click()
    await items.selectOption('open_artifact')
    await output.selectOption({
      label: 'Circulation / Local preview writer / pressure.csv',
    })
    await add.click()
    const selectedView = dashboard
      .getByRole('combobox', { name: 'Dashboard', exact: true })
      .locator('option:checked')
    await dashboard
      .getByRole('button', { name: 'Open dashboard', exact: true })
      .click()
    await expect(selectedView).toHaveText('Live preview')
    await expect(
      dashboard.getByRole('heading', { name: 'Simulation preview' })
    ).toBeVisible()
    await expect(
      dashboard.getByRole('button', { name: 'Start run' })
    ).toBeVisible()
    await expect(
      dashboard.getByRole('button', { name: 'Save dashboard' })
    ).toHaveCount(0)
    expect(await readFile(file, 'utf8')).toBe(original)

    await dashboard
      .getByRole('button', { name: 'Back to dashboard editor', exact: true })
      .click()
    await expect(selectedView).toHaveText('Live preview')
    await expect(
      dashboard.getByRole('textbox', { name: 'Name', exact: true })
    ).toHaveValue('Live preview')
    await dashboard.getByRole('button', { name: 'Set as default' }).click()
    await dashboard.getByRole('button', { name: 'Save dashboard' }).click()
    await expect(dashboard).toBeHidden()

    const saved = JSON.parse(await readFile(file, 'utf8')).extensions[
      'dealiix.dashboard.v1'
    ]
    expect(Object.keys(saved.views)).toHaveLength(2)
    expect(saved.views[saved.default_view]).toMatchObject({
      name: 'Live preview',
      panels: [
        {
          label: 'Run',
          items: [{ kind: 'run_controls' }, { kind: 'run_status' }],
        },
        {
          label: 'Simulation preview',
          items: [
            {
              kind: 'image',
              source: {
                node_path: ['circulation', 'solver'],
                name: 'preview.png',
              },
            },
            {
              kind: 'csv_plot',
              source: {
                node_path: ['circulation', 'solver'],
                name: 'pressure.csv',
              },
              x_column: 'time',
              y_columns: ['inlet_pressure', 'outlet_pressure'],
            },
            {
              kind: 'open_artifact',
              source: {
                node_path: ['circulation', 'solver'],
                name: 'pressure.csv',
              },
            },
          ],
        },
      ],
    })

    await importWorkflow()
    await open('Open')
    await expect(
      dashboard
        .getByLabel('Dashboard', { exact: true })
        .locator('option:checked')
    ).toHaveText('Live preview · Default')
    await dashboard.getByRole('button', { name: 'Start run' }).click()
    const status = dashboard.getByRole('status')
    await expect(status).toContainText('running')
    const image = dashboard.getByRole('img', { name: 'preview.png' })
    const plot = dashboard.getByRole('img', { name: 'pressure.csv' })
    await expect(image).toBeVisible()
    await plot.scrollIntoViewIfNeeded()
    await expect(plot).toBeVisible()
    await expect(
      dashboard.getByText('inlet_pressure', { exact: true })
    ).toBeVisible()
    await expect(
      dashboard.getByText('outlet_pressure', { exact: true })
    ).toBeVisible()
    const initialImage = await image.getAttribute('data-revision')
    const initialPlot = await plot.getAttribute('data-revision')
    expect(initialImage).toBeTruthy()
    expect(initialPlot).toBeTruthy()
    await Promise.all([
      expect
        .poll(() => image.getAttribute('data-revision'))
        .not.toBe(initialImage),
      expect
        .poll(() => plot.getAttribute('data-revision'))
        .not.toBe(initialPlot),
    ])
    await expect(status).toContainText('running')
    await dashboard.screenshot({
      path: info.outputPath('live-preview.png'),
      scale: 'css',
    })
    await expect(status).toContainText('succeeded', { timeout: 15000 })
    const id = await status.locator('code').innerText()
    const executorFile = await readFile(join(runs, id, 'preview.png'))
    expect(executorFile.subarray(1, 4).toString()).toBe('PNG')
    const csv = await readFile(join(runs, id, 'pressure.csv'), 'utf8')
    expect(csv).toMatch(/^time,inlet_pressure,outlet_pressure\n/)
    const download = info.outputPath('downloaded-pressure.csv')
    await app.evaluate(({ dialog }, filePath) => {
      dialog.showSaveDialog = async () => ({ canceled: false, filePath })
    }, download)
    const result = dashboard.getByRole('button', {
      name: 'Save result',
      exact: true,
    })
    await result.click()
    await expect
      .poll(() => readFile(download, 'utf8').catch(() => ''))
      .toBe(csv)
  } finally {
    await app.close()
  }
})
