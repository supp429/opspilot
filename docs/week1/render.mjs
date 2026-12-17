import assert from 'node:assert/strict'
import { mkdir } from 'node:fs/promises'
import { dirname, relative, resolve } from 'node:path'
import { fileURLToPath, pathToFileURL } from 'node:url'

const directory = dirname(fileURLToPath(import.meta.url))
const playwrightPath = process.env.OPSPILOT_PLAYWRIGHT_PATH
if (!playwrightPath) throw new Error('Set OPSPILOT_PLAYWRIGHT_PATH to the installed Playwright index.mjs file.')
const { chromium } = await import(pathToFileURL(resolve(playwrightPath)))
const baseURL = process.env.OPSPILOT_URL || 'http://127.0.0.1:8765'
const browser = await chromium.launch({ headless: true })

try {
  if (!process.argv.includes('--pdf-only')) {
    await mkdir(resolve(directory, 'screenshots'), { recursive: true })
    const context = await browser.newContext({ viewport: { width: 1320, height: 1200 }, deviceScaleFactor: 2, colorScheme: 'dark' })
    const page = await context.newPage()
    const errors = []
    page.on('pageerror', (error) => errors.push(error.message))
    await page.goto(baseURL, { waitUntil: 'networkidle' })
    assert.equal(await page.locator('html').getAttribute('data-theme'), 'dark')
    await page.getByRole('button', { name: 'Prod', exact: true }).click()
    await page.waitForFunction(() => document.querySelectorAll('.sv-region').length === 4)
    await page.getByRole('button', { name: 'Run triage', exact: true }).waitFor({ state: 'visible' })
    await page.evaluate(() => document.fonts.ready)

    const main = await page.locator('.main').boundingBox()
    const clusters = await page.locator('.card').filter({ has: page.getByRole('heading', { name: 'Clusters', exact: true }) }).boundingBox()
    await page.screenshot({
      path: resolve(directory, 'screenshots/overview.png'), animations: 'disabled',
      clip: { x: main.x, y: 0, width: main.width, height: Math.ceil(clusters.y + clusters.height + 8) },
    })

    await page.getByRole('link', { name: 'Triage', exact: true }).click()
    await page.locator('.finding-block').first().waitFor()
    assert.match(await page.locator('.finding').first().innerText(), /ocp-prod01/)
    assert.match(await page.locator('.card').innerText(), /Rules-based analysis/)
    const finding = await page.locator('.finding').first().boundingBox()
    await page.screenshot({
      path: resolve(directory, 'screenshots/triage.png'), animations: 'disabled',
      clip: { x: finding.x - 10, y: finding.y - 6, width: finding.width + 20, height: finding.height + 12 },
    })
    assert.deepEqual(errors, [], 'The dashboard reported browser errors')
    await context.close()
    console.log('Captured dark-mode production overview and rules-based triage screenshots.')
  }

  const page = await browser.newPage({ viewport: { width: 816, height: 1056 }, deviceScaleFactor: 1 })
  await page.goto(pathToFileURL(resolve(directory, 'overview.html')).href, { waitUntil: 'networkidle' })
  await page.evaluate(() => document.fonts.ready)
  await page.emulateMedia({ media: 'print' })
  const checks = await page.evaluate(() => ({
    images: [...document.images].map((image) => ({ source: image.getAttribute('src'), loaded: image.complete && image.naturalWidth > 0 })),
    pages: [...document.querySelectorAll('.page')].map((section, index) => {
      const footer = section.querySelector('.footer').getBoundingClientRect()
      const contentBottom = Math.max(...[...section.children].filter((element) => !element.classList.contains('footer')).map((element) => element.getBoundingClientRect().bottom))
      return { page: index + 1, clearance: Math.round(footer.top - contentBottom) }
    }),
  }))
  console.log(JSON.stringify(checks, null, 2))
  assert.ok(checks.images.every((image) => image.loaded), 'A document image did not load')
  assert.ok(checks.pages.every((page) => page.clearance >= 10), 'Document content overlaps a page footer')
  assert.equal(checks.pages.length, 3, 'The brief should contain two overview pages and one approach page')
  for (const [filename, pageRanges, title] of [
    ['OpsPilot-overview.pdf', '1-2', 'OpsPilot | Project overview'],
    ['OpsPilot-overview-and-approach.pdf', '1-3', 'OpsPilot | Project overview and vibe coding approach'],
    ['OpsPilot-vibe-coding-approach.pdf', '3', 'OpsPilot | My vibe coding approach'],
  ]) {
    await page.evaluate((title) => { document.title = title }, title)
    await page.pdf({ path: resolve(directory, filename), pageRanges, format: 'Letter', preferCSSPageSize: true, printBackground: true, tagged: true })
    console.log(`Created ${relative(process.cwd(), resolve(directory, filename))}`)
  }
} finally {
  await browser.close()
}
