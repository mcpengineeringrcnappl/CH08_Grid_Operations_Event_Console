import { chromium } from 'playwright'
import { mkdir } from 'node:fs/promises'
import { resolve } from 'node:path'

const base = process.env.WORKBENCH_URL ?? 'http://localhost:5181'
const output = resolve('../docs/screenshots')
await mkdir(output, { recursive: true })
const browser = await chromium.launch({ headless: true })
const page = await browser.newPage({ viewport: { width: 1440, height: 1000 }, deviceScaleFactor: 1, reducedMotion: 'reduce' })
const failures = []
page.on('pageerror', (error) => failures.push(error.message))

async function capture(route, file, fullPage = true) {
  if (route) await page.goto(`${base}${route}`, { waitUntil: 'networkidle' })
  await page.locator('h1').first().waitFor()
  const style = fullPage ? await page.addStyleTag({ content: '.topbar{position:static!important;backdrop-filter:none!important}' }) : null
  await page.screenshot({ path: resolve(output, file), fullPage, animations: 'disabled' })
  if (style) await style.evaluate((element) => element.remove())
  console.log(`Captured ${file}`)
}

try {
  await capture('/', '01-grid-event-console.png')
  await page.getByLabel('Grid operation').selectOption('diagnostics')
  await page.getByRole('button', { name: 'Inspect asset context' }).click()
  await page.getByRole('region', { name: 'Grid request result' }).waitFor()
  await capture(null, '02-routed-diagnostics.png')
  await page.getByRole('button', { name: 'Start live feed' }).click()
  await page.getByText('Synthetic asset status snapshot refreshed.').waitFor()
  await capture(null, '03-live-subscription.png')
  await page.getByLabel('Demo identity').selectOption('demo-admin')
  await page.getByRole('button', { name: 'Simulate event' }).click()
  const notice = await page.getByRole('status').filter({ hasText: 'Synthetic event GE-' }).textContent()
  const eventId = notice?.match(/GE-[A-Z0-9]+/)?.[0]
  if (!eventId) throw new Error('Synthetic event response did not include its event ID')
  await page.locator(`[data-event-id="${eventId}"]`).waitFor()
  await capture(null, '04-synthetic-event.png')
  await page.getByRole('button', { name: 'Stop feed' }).click()
  await capture('/capabilities', '05-live-mcp-capabilities.png')
  await capture('/knowledge/streamable-http', '06-streamable-http-learning.png')
  await capture('/knowledge/routing', '07-routing-headers-learning.png')
  await capture('/knowledge/auth', '08-routing-trust-learning.png')
  await capture('/knowledge/subscriptions', '09-subscriptions-learning.png')
  await capture('/knowledge/cursor', '10-cursor-replay-learning.png')
  await capture('/quiz', '11-check-understanding.png')
  await capture('/api', '12-api-explorer.png')
  await page.goto(`${base}/docs/`, { waitUntil: 'networkidle' })
  await page.locator('.swagger-ui .opblock').first().waitFor()
  await page.screenshot({ path: resolve(output, '13-swagger.png'), fullPage: true, animations: 'disabled' })
  await page.goto(`${base}/`, { waitUntil: 'networkidle' })
  await page.getByLabel('Demo identity').selectOption('demo-admin')
  await page.getByRole('link', { name: 'Event controls' }).waitFor()
  await capture('/admin', '14-event-controls.png')
  await capture('/history', '15-grid-history.png')
  await page.goto(`${base}/`, { waitUntil: 'networkidle' })
  await page.getByRole('button', { name: 'Start live feed' }).click()
  await page.getByText('Synthetic asset status snapshot refreshed.').waitFor()
  await page.setViewportSize({ width: 390, height: 844 })
  await capture('/', '16-grid-mobile.png')
  if (failures.length) throw new Error(`Browser errors: ${failures.join('; ')}`)
} finally {
  await browser.close()
}
