import { expect, test } from '@playwright/test'

test('live subscription receives a workspace event and cursor advances', async ({ page }) => {
  await page.goto('/')
  await expect(page.getByRole('heading', { name: /Route the signal/ })).toBeVisible()
  await page.getByRole('button', { name: 'Start live feed' }).click()
  await expect(page.getByText('Synthetic asset status snapshot refreshed.')).toBeVisible()
  const firstCursor = Number(await page.locator('.cursor-value').textContent())
  await page.getByLabel('Demo identity').selectOption('demo-admin')
  await page.getByRole('button', { name: 'Simulate event' }).click()
  const notice = page.getByRole('status').filter({ hasText: /Synthetic event GE-/ })
  await expect(notice).toBeVisible()
  const noticeText = await notice.textContent() ?? ''
  const eventId = noticeText.match(/GE-[A-Z0-9]+/)?.[0]
  const eventCursor = Number(noticeText.match(/cursor (\d+)/)?.[1])
  expect(eventId).toBeTruthy()
  expect(eventCursor).toBeGreaterThan(firstCursor)
  const eventRow = page.locator(`[data-event-id="${eventId}"]`)
  await expect(eventRow).toContainText(/Synthetic operator drill \d+: status threshold crossed\./)
  await expect(page.locator('.cursor-value')).toHaveText(String(eventCursor))
  await page.getByRole('button', { name: 'Stop feed' }).click()
  await expect(page.getByRole('button', { name: 'Start live feed' })).toBeVisible()
})

test('authenticated Streamable HTTP rejects missing and mismatched routing headers', async ({ request }) => {
  const body = { jsonrpc: '2.0', id: 'grid-route-8', method: 'server/discover', params: { _meta: {
    'io.modelcontextprotocol/protocolVersion': '2026-07-28',
    'io.modelcontextprotocol/clientCapabilities': {},
  } } }
  const endpoint = 'http://localhost:8008/mcp/'
  const missing = await request.post(endpoint, { headers: { Authorization: 'Bearer demo-operator' }, data: body })
  expect(missing.status()).toBe(400)
  const mismatch = await request.post(endpoint, { headers: { Authorization: 'Bearer demo-operator',
    'Mcp-Method': 'tools/call', 'MCP-Protocol-Version': '2026-07-28' }, data: body })
  expect(mismatch.status()).toBe(400)
  const unauthorized = await request.post(endpoint, { headers: { Authorization: 'Bearer forged',
    'Mcp-Method': 'server/discover', 'MCP-Protocol-Version': '2026-07-28' }, data: body })
  expect(unauthorized.status()).toBe(401)
})

test('routed diagnostics, capabilities, API Explorer, Swagger and quiz work', async ({ page }) => {
  await page.goto('/')
  await page.getByLabel('Grid operation').selectOption('diagnostics')
  await page.getByRole('button', { name: 'Inspect asset context' }).click()
  await expect(page.getByRole('region', { name: 'Grid request result' })).toBeVisible()
  await expect(page.getByText('BREAKER-TEMP-04')).toBeVisible()
  await page.goto('/capabilities')
  await expect(page.getByRole('heading', { name: 'Grid capabilities' })).toBeVisible()
  await expect(page.getByRole('heading', { name: 'routed diagnostics' })).toBeVisible()
  await page.goto('/api')
  await expect(page.getByText(/Grid Operations Event Console API/i)).toBeVisible()
  await expect(page.getByText('/api/v1/subscriptions/stream').first()).toBeVisible()
  await page.goto('/docs/')
  await expect(page.locator('.swagger-ui .opblock').first()).toBeVisible()
  await page.goto('/quiz')
  await expect(page.locator('.quiz-question')).toHaveCount(7)
})

test('workspace isolation and mobile layouts remain bounded', async ({ page, request }) => {
  await page.goto('/')
  await page.getByLabel('Demo identity').selectOption('demo-operator')
  await expect(page.getByLabel('Grid workspace').locator('option')).toHaveCount(1)
  const denied = await request.get('http://localhost:8008/api/v1/assets?workspace_id=grid-south', {
    headers: { Authorization: 'Bearer demo-operator' },
  })
  expect(denied.status()).toBe(403)
  for (const width of [1440, 390, 320]) {
    await page.setViewportSize({ width, height: 900 })
    for (const route of ['/', '/capabilities', '/history', '/knowledge/streamable-http', '/knowledge/subscriptions', '/knowledge/cursor', '/quiz', '/api']) {
      await page.goto(route)
      await expect(page.locator('h1').first()).toBeVisible()
      expect(await page.evaluate(() => document.documentElement.scrollWidth > innerWidth), `${route} overflows at ${width}px`).toBe(false)
    }
  }
  expect(await page.locator('.sidebar-bottom a').last().textContent()).toContain('Check My Understanding')
})
