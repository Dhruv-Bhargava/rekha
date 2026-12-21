import {expect, test} from '@playwright/test'
import QRCode from 'qrcode'

test('decodes a generated image and exchanges a live Guardian response', async ({page, browser}) => {
  await page.goto('/')
  expect(await page.evaluate(() => window.isSecureContext && typeof navigator.mediaDevices?.getUserMedia === 'function')).toBe(true)
  await page.getByRole('button', {name: 'Start protection'}).click()
  await page.getByRole('button', {name: 'Scan a payment QR'}).click()
  const payload = 'upi://pay?pa=jury.merchant%40test&pn=Jury%20Merchant&am=431.25'
  await page.locator('input[type=file]').setInputFiles({
    name: 'jury-test.png', mimeType: 'image/png', buffer: await QRCode.toBuffer(payload),
  })
  await expect(page.getByLabel('Decoded or pasted payload')).toHaveValue(payload)
  await page.getByRole('button', {name: 'Analyse destination'}).click()
  await expect(page.getByText('jury.merchant@test', {exact: true})).toBeVisible()
  await expect(page.getByText('₹431.25', {exact: true})).toBeVisible()

  await page.getByRole('navigation').getByRole('button', {name: 'Guardian'}).click()
  await page.getByRole('button', {name: 'Create invitation'}).click()
  const url = await page.getByRole('link', {name: 'Open Guardian invitation'}).getAttribute('href')
  const guardianContext = await browser.newContext({viewport: {width: 390, height: 844}, isMobile: true, hasTouch: true})
  const guardian = await guardianContext.newPage()
  await guardian.goto(url!)
  await guardian.getByLabel('I consent to receive').check()
  await guardian.getByRole('button', {name: 'Accept invitation'}).click()
  await expect(guardian.getByText('Guardian paired', {exact: true})).toBeVisible()
  await expect(guardian.getByText('Live connection', {exact: true})).toBeVisible()

  await page.getByRole('navigation').getByRole('button', {name: 'Jury console'}).click()
  const scenario = page.locator('section').filter({has: page.getByRole('heading', {name: 'Digital arrest', exact: true})})
  await scenario.getByRole('button', {name: 'Start scenario'}).click()
  for (let index = 0; index < 3; index++) await scenario.getByRole('button', {name: 'Advance event'}).click()
  await expect(scenario.getByText('85/100')).toBeVisible()
  await expect(guardian.getByText('Critical', {exact: true})).toBeVisible()
  await guardian.getByRole('button', {name: 'Mark as read'}).click()
  await guardian.getByRole('button', {name: 'Verify', exact: true}).click()
  await expect(guardian.getByText('Recommendation recorded · Verify')).toBeVisible()

  await page.getByRole('button', {name: 'Analyst view'}).click()
  await page.getByRole('button', {name: /Digital arrest/}).click()
  await expect(page.getByText(/Guardian recommends verify/)).toBeVisible()
  await page.getByRole('listitem').filter({hasText: 'Safety disabled'}).filter({has: page.getByRole('checkbox')}).getByRole('checkbox').check()
  await page.getByRole('button', {name: 'Recompute counterfactual'}).click()
  await expect(page.getByText('Model sensitivity · 85 → 55')).toBeVisible()
  await page.getByRole('button', {name: 'Record decision'}).click()
  await expect(page.getByText(/Analyst decided · Guardian recommends verify/)).toBeVisible()
  await guardianContext.close()
})

