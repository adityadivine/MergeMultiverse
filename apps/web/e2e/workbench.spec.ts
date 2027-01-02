import { expect, test } from '@playwright/test';

test('static mode workbench renders and switches tabs accessibly', async ({ page }) => {
  await page.goto('/');
  await expect(page.getByText(/Local Engine Disconnected/i)).toBeVisible();

  await page.getByRole('tab', { name: /Multiverse/i }).click();
  await expect(page.getByText(/Multiverse Explorer \(Synthetic Demo\)/i)).toBeVisible();

  await page.getByRole('tab', { name: /Commutativity/i }).click();
  await expect(page.getByText(/Pairwise Commutativity Matrix \(Synthetic Demo\)/i)).toBeVisible();

  await page.getByRole('tab', { name: /Local AI/i }).click();
  await expect(page.getByText(/Unavailable in Static Mode/i)).toBeVisible();
});
