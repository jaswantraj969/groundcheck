import { expect, test, type Page } from '@playwright/test'

const OUT = '../docs/portfolio/screenshots'
const admin = { email: process.env.GROUNDCHECK_DEMO_ADMIN_EMAIL ?? '', password: process.env.GROUNDCHECK_DEMO_ADMIN_PASSWORD ?? '' }

async function signIn(page: Page) {
  await page.goto('/')
  await page.getByLabel('E-mail').fill(admin.email)
  await page.getByLabel('Password').fill(admin.password)
  await page.getByRole('button', { name: 'Sign in' }).click()
  await expect(page.getByLabel('Answer policy')).toBeVisible()
}

test('portfolio screenshots (demo corpus only)', async ({ page, request }) => {
  test.skip(!admin.email || !admin.password, 'set GROUNDCHECK_DEMO_ADMIN_EMAIL and _PASSWORD')

  // Only the demo corpus in the workspace, at the demo's operating point (50%, as seeded).
  const login = await request.post('/api/auth/login', { data: admin })
  const headers = { Authorization: `Bearer ${(await login.json()).token}` }
  const docs = (await (await request.get('/api/admin/documents', { headers })).json()) as { id: string; attribution: string }[]
  for (const d of docs.filter((d) => !d.attribution.startsWith('The Twelve-Factor App'))) {
    await request.delete(`/api/admin/documents/${d.id}`, { headers })
  }
  await request.put('/api/admin/settings', { headers, data: { operating_point: '0.5' } })

  await signIn(page)

  // 1. A cited answer, with its source passage open.
  await page.getByLabel('Question').fill('What is a backing service?')
  await page.getByRole('button', { name: 'Ask', exact: true }).last().click()
  const answer = page.getByRole('region', { name: 'Answer' }).first()
  await expect(answer.getByRole('listitem').first()).toBeVisible()
  await answer.getByRole('button', { name: /Show source/ }).first().click()
  await expect(page.getByRole('complementary', { name: 'Source passage' })).toBeVisible()
  await page.screenshot({ path: `${OUT}/01-cited-answer.png` })

  // 2. An abstention on a question the documents do not cover.
  await page.getByLabel('Question').fill('What is the capital of Australia?')
  await page.getByRole('button', { name: 'Ask', exact: true }).last().click()
  await expect(page.getByRole('region', { name: 'Answer' }).first()).toContainText('No answer given')
  await page.screenshot({ path: `${OUT}/02-abstention.png` })

  // 3. Operating points with the numbers measured on SQuAD 2.0 test.
  await page.getByRole('button', { name: 'Admin' }).click()
  await page.getByRole('button', { name: 'Settings' }).click()
  await expect(page.getByRole('group', { name: 'Operating point' })).toBeVisible()
  await page.screenshot({ path: `${OUT}/03-operating-points.png` })

  // 4. The evaluation page (generated tables).
  await page.getByRole('button', { name: 'Evaluation' }).click()
  await expect(page.getByText('1. Fixed-coverage operating points (frozen thresholds)')).toBeVisible()
  await page.getByText('1. Fixed-coverage operating points (frozen thresholds)').scrollIntoViewIfNeeded()
  await page.screenshot({ path: `${OUT}/04-evaluation.png` })
})
