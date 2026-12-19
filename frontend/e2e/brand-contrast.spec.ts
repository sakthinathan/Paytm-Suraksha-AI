import { expect, test } from '@playwright/test'

test.describe('landing page Paytm wordmark contrast', () => {
  test('renders Paytm in navy and (AI) in cyan under OS dark mode on white header', async ({ page }, testInfo) => {
    await page.emulateMedia({ colorScheme: 'dark' })
    await page.goto('/')

    const header = page.locator('header.landing-header')
    const paytmSpan = header.getByText('Paytm', { exact: true })
    const surakshSpan = header.getByText('Suraksh', { exact: true })
    const aiSpan = header.getByText('(AI)', { exact: true })

    await expect(paytmSpan).toBeVisible()
    await expect(surakshSpan).toBeVisible()
    await expect(aiSpan).toBeVisible()

    const colors = await page.evaluate(() => {
      const hdr = document.querySelector('header.landing-header')!
      const spans = Array.from(hdr.querySelectorAll('span'))
      const find = (text: string) => spans.find(s => s.textContent?.trim() === text)!
      return {
        paytm: getComputedStyle(find('Paytm')).color,
        suraksh: getComputedStyle(find('Suraksh')).color,
        ai: getComputedStyle(find('(AI)')).color,
      }
    })

    expect(colors.paytm).toBe('rgb(0, 41, 112)') // #002970
    expect(colors.suraksh).toBe('rgb(51, 65, 85)') // #334155
    expect(colors.ai).toBe('rgb(0, 186, 242)') // #00BAF2

    if (testInfo.project.name === 'desktop') {
      await page.screenshot({ path: '../docs/screenshots/landing-dark-mode-after.png', fullPage: false })
    }
  })

  test('renders Paytm wordmark clearly in light mode too', async ({ page }) => {
    await page.emulateMedia({ colorScheme: 'light' })
    await page.goto('/')

    const paytmSpan = page.locator('header.landing-header').getByText('Paytm', { exact: true })
    await expect(paytmSpan).toBeVisible()
    const color = await paytmSpan.evaluate(el => getComputedStyle(el).color)
    expect(color).toBe('rgb(0, 41, 112)')
  })
})
