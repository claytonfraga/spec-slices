import { expect } from '@playwright/test'
import { createBdd } from 'playwright-bdd'

const { Given, When, Then, BeforeStep, AfterStep } = createBdd()

BeforeStep(async ({ page, $testInfo, $bddContext }) => {
  if ($bddContext.bddTestData.steps.findIndex(s => s.keywordType !== "Context") === $bddContext.stepIndex)
    await $testInfo.attach('initial', { body: await page.screenshot(), contentType: 'image/png' })
})
AfterStep(async ({ page, $step }) => {
  await $step.attach($step.error ? 'failure' : 'state', {
    body: await page.screenshot(), contentType: 'image/png',
  })
})

Given('que estou na página {string}', async ({ page, baseURL }, path: string) => {
  if (!baseURL || new URL(path, baseURL).origin !== new URL(baseURL).origin)
    throw new Error('Provide a test baseURL and a same-origin path')
  const response = await page.goto(path)
  expect(response?.ok()).toBeTruthy()
})
When('preencho o campo {string} com {string}', async ({ page }, label: string, value: string) => {
  await page.getByLabel(label, { exact: true }).fill(value)
})
When('aciono o botão {string}', async ({ page }, name: string) => {
  await page.getByRole('button', { name, exact: true }).click()
})
When('sigo o link {string}', async ({ page }, name: string) => {
  await page.getByRole('link', { name, exact: true }).click()
})
Then('devo ver o texto {string}', async ({ page }, text: string) => {
  await expect(page.getByText(text, { exact: true })).toBeVisible()
})
Then('devo ver o título {string}', async ({ page }, name: string) => {
  await expect(page.getByRole('heading', { name, exact: true })).toBeVisible()
})
Then('o botão {string} deve estar desabilitado', async ({ page }, name: string) => {
  await expect(page.getByRole('button', { name, exact: true })).toBeDisabled()
})
