import { test, expect } from '@playwright/test';

test('demo modules stay unloaded for unknown capability and unmount on revocation', async ({ page }) => {
  const simulatorRequests: string[] = [];
  page.on('request', request => { if (/\/(DemoTools|ChannelIntake|ClientChatSimulator)\.tsx/.test(request.url())) simulatorRequests.push(request.url()); });
  await page.goto('/tests/fixtures/demo-capabilities.html');
  await expect(page.getByRole('heading', { name: 'Demo capability fixture' })).toBeVisible();
  await expect(page.getByText('Demo tools', { exact: true })).toHaveCount(0);
  expect(simulatorRequests).toEqual([]);
  await page.getByRole('button', { name: 'Fixture allow' }).click();
  await expect(page.getByText('Demo tools', { exact: true })).toBeVisible();
  expect(simulatorRequests.length).toBeGreaterThan(0);
  await page.getByText('Demo tools', { exact: true }).click();
  await page.getByRole('button', { name: 'Open client chat simulator' }).click();
  await expect(page.getByRole('dialog')).toBeVisible();
  await page.getByRole('button', { name: 'Close and keep draft' }).click();
  await page.getByRole('button', { name: 'Fixture revoke' }).click();
  await expect(page.getByText('Demo tools', { exact: true })).toHaveCount(0);
  await expect(page.getByRole('dialog')).toHaveCount(0);
});
