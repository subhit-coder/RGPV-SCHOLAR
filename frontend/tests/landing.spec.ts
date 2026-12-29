import { AxeBuilder } from '@axe-core/playwright'
import { expect, type Page, test } from '@playwright/test'

async function accessibility(page: Page) {
  const { violations } = await new AxeBuilder({ page })
    .withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa'])
    .analyze()
  expect(violations.map(({ id, nodes }) => [id, nodes.map((n) => n.target)])).toEqual([])
}

test('home, section links, disclosures and keyboard navigation', async ({ page }) => {
  const errors: string[] = []
  page.on('pageerror', (err) => errors.push(err.message))
  await page.goto('/')
  await page.keyboard.press('Tab')
  await expect(page.getByText('Skip to content')).toBeFocused()
  await page.getByRole('link', { name: 'Explore tools' }).click()
  await expect(page.locator('#tools')).toBeInViewport()
  await expect(page).toHaveURL(/#tools$/)
  await page.getByRole('button', { name: /AI Tutor/ }).click()
  await expect(page.getByRole('dialog')).toContainText('reference to the exact page')
  await page.keyboard.press('Escape')
  await expect(page.getByRole('button', { name: /AI Tutor/ })).toBeFocused()
  await page.getByRole('link', { name: 'FAQs' }).click()
  await page.locator('summary').first().click()
  await expect(page.getByText(/Always confirm official notices/)).toBeVisible()
  await page.getByRole('link', { name: 'Home', exact: true }).click()
  await expect(page.locator('h1')).toBeInViewport()
  expect(errors).toEqual([])
})

test('interactive tour and filter work without a login or demo response', async ({ page }) => {
  await page.goto('/')
  await page.locator('main').getByRole('button', { name: 'How it works' }).click()
  const dialog = page.getByRole('dialog')
  await expect(dialog.getByRole('button', { name: 'Back' })).toBeDisabled()
  await dialog.getByRole('button', { name: 'Next' }).click()
  await dialog.getByRole('button', { name: 'Back' }).click()
  await dialog.getByRole('button', { name: 'Next' }).click()
  await dialog.getByRole('button', { name: 'Next' }).click()
  await expect(dialog).toContainText('Check the source')
  await dialog.getByText('Explore tools').click()
  await dialog.getByRole('searchbox').fill('photo')
  await dialog.getByRole('button', { name: 'Photo Solver' }).click()
  await expect(dialog).toContainText('Student access')
  await dialog.getByRole('button', { name: 'Close' }).click()
  await expect(dialog).toHaveCount(0)
})

test('desktop, tablet and narrow layouts fit in both languages', async ({ page }) => {
  await page.goto('/')
  for (const lang of ['en', 'hi']) {
    await page.getByRole('combobox').selectOption(lang)
    for (const width of [1440, 1280, 1024, 971, 800, 768, 710, 390, 360, 320]) {
      await page.setViewportSize({ width, height: 800 })
      await page.evaluate(() => document.fonts.ready)
      const dims = await page.evaluate(() => {
        const heading = document.querySelector('h1')
        const hero = document.querySelector<HTMLImageElement>('.artwork img')
        if (!heading || !hero) throw Error('Hero missing')
        return {
          width: document.documentElement.scrollWidth,
          lines: Math.round(
            heading.offsetHeight / Number.parseFloat(getComputedStyle(heading).lineHeight),
          ),
          photo: hero.naturalWidth,
        }
      })
      expect(dims.width, `${lang} ${width}`).toBe(width)
      expect(dims.lines, `${lang} ${width}`).toBe(2)
      expect(dims.photo).toBeGreaterThan(1000)
    }
  }
})

test('mobile menu, Hindi, dark theme and dialog accessibility', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 })
  await page.goto('/')
  await page.getByRole('button', { name: 'Menu' }).click()
  await expect(page.getByRole('link', { name: 'Home', exact: true })).toBeFocused()
  await page.keyboard.press('Escape')
  await expect(page.getByRole('button', { name: 'Menu' })).toBeFocused()
  await page.getByRole('button', { name: /dark mode/ }).click()
  await page.getByRole('combobox').selectOption('hi')
  await page.reload()
  await expect(page.locator('html')).toHaveAttribute('lang', 'hi')
  await expect(page.locator('html')).toHaveAttribute('data-theme', 'dark')
  await page.getByRole('button', { name: 'मेन्यू' }).click()
  await page.getByRole('link', { name: 'स्टडी टूल्स', exact: true }).click()
  await page.getByRole('button', { name: 'स्टडी टूल खोजें' }).click()
  await page.getByRole('searchbox').fill('फोटो')
  await expect(page.getByRole('dialog')).toContainText('फोटो से हल')
  await accessibility(page)
})

test('light and dark home pass automated accessibility rules', async ({ page }) => {
  await page.goto('/')
  await accessibility(page)
  await page.getByRole('button', { name: /dark mode/ }).click()
  await accessibility(page)
})

test('status handles a network error then retries against real local FastAPI', async ({ page }) => {
  // Development StrictMode can cancel the first fetch and start another.
  await page.route('**/health/live', (route) => route.abort())
  await page.goto('/status')
  await expect(page.getByText(/couldn’t reach/)).toBeVisible()
  await page.unroute('**/health/live')
  const response = page.waitForResponse('http://127.0.0.1:8000/health/live')
  await page.getByRole('button', { name: 'Check again' }).click()
  expect((await response).status()).toBe(200)
  await expect(page.getByText('The study API is responding.')).toBeVisible()
  await expect(page.getByText('Database readiness couldn’t be confirmed.')).toBeVisible()
  await page.getByRole('link', { name: 'Back to home' }).click()
  await expect(page.locator('h1')).toContainText('RGPV')
})

test('a ready database does not claim published study materials', async ({ page }) => {
  await page.route('**/health/ready', (route) =>
    route.fulfill({
      status: 200,
      json: { status: 'ready' },
      headers: { 'access-control-allow-origin': 'http://127.0.0.1:5173' },
    }),
  )
  await page.goto('/status')
  await expect(page.getByText('The study API is responding.')).toBeVisible()
  await expect(page.getByText('The database is ready for study requests.')).toBeVisible()
  await expect(page.getByText(/not whether course materials are published/)).toBeVisible()
})
