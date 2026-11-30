import { expect, test, type Page } from '@playwright/test'

// Upload -> ask -> cited answer -> abstention, through the real UI, API, worker and model.
const admin = { email: process.env.GROUNDCHECK_DEMO_ADMIN_EMAIL ?? '', password: process.env.GROUNDCHECK_DEMO_ADMIN_PASSWORD ?? '' }

async function signIn(page: Page) {
  await page.goto('/')
  await page.getByLabel('E-mail').fill(admin.email)
  await page.getByLabel('Password').fill(admin.password)
  await page.getByRole('button', { name: 'Sign in' }).click()
  await expect(page.getByLabel('Answer policy')).toContainText('measured on SQuAD 2.0 test; may differ on your documents')
}

test('upload, cited answer, abstention', async ({ page }) => {
  test.skip(!admin.email || !admin.password, 'set GROUNDCHECK_DEMO_ADMIN_EMAIL and _PASSWORD')
  const run = Date.now().toString(36)
  await signIn(page)

  // Upload a small document; the worker ingests it.
  await page.getByRole('button', { name: 'Admin' }).click()
  const form = page.getByRole('form', { name: 'Upload a document' })
  await form.locator('input[type=file]').setInputFiles({
    name: `orchard-${run}.md`,
    mimeType: 'text/markdown',
    buffer: Buffer.from(
      `# Zebulon orchard\n\nThe Zebulon orchard grows 412 quince trees on its northern slope. (e2e run ${run})\n`,
    ),
  })
  await form.getByLabel('Title (optional)').fill(`Zebulon orchard ${run}`)
  await form.getByRole('button', { name: 'Upload' }).click()
  await expect(form.getByRole('status')).toContainText('being processed')
  const row = page.getByRole('row', { name: new RegExp(`Zebulon orchard ${run}`) })
  await expect(async () => {
    await page.getByRole('button', { name: 'Refresh' }).click()
    await expect(row).toContainText('ready', { timeout: 2_000 })
  }).toPass({ timeout: 120_000 })

  // A question the document answers: a cited answer with a source-support label.
  await page.getByRole('button', { name: 'Ask', exact: true }).click()
  await page.getByLabel('Question').fill('How many quince trees does the Zebulon orchard grow?')
  await page.getByRole('button', { name: 'Ask', exact: true }).last().click()
  const answer = page.getByRole('region', { name: 'Answer' }).first()
  await expect(answer.getByRole('listitem').first()).toContainText('412')
  await expect(answer.getByRole('listitem').first()).toContainText(/Found in source|Not found in source/)
  await answer.getByRole('button', { name: /Show source/ }).first().click()
  await expect(page.getByRole('complementary', { name: 'Source passage' })).toContainText('412 quince trees')
  await expect(answer).toContainText('Source support is not the same as correctness')

  // A question no document covers: an abstention with its reason.
  await page.getByLabel('Question').fill('What is the capital of Australia?')
  await page.getByRole('button', { name: 'Ask', exact: true }).last().click()
  const abstention = page.getByRole('region', { name: 'Answer' }).first()
  await expect(abstention).toContainText('What is the capital of Australia?')
  await expect(abstention.getByRole('status').first()).toContainText('No answer given')
  await expect(abstention.getByRole('status').first()).toContainText('Reason:')

  // Clean up: the demo workspace keeps only the demo corpus.
  await page.getByRole('button', { name: 'Admin' }).click()
  await row.getByRole('button', { name: 'Delete' }).click()
  await expect(row).toHaveCount(0)
})
