import { test, expect } from '@playwright/test';

test('supplied frames run once, pause, honour reduced motion and wait offscreen', async ({page}) => {
  await page.emulateMedia({reducedMotion:'no-preference'});
  await page.goto('/tests/fixtures/brand.html');
  const visible = page.locator('#animated img');
  const offscreen = page.locator('#offscreen img');
  await expect(visible).toHaveAttribute('src','/demo-mascot/money-5.webp');
  await expect(offscreen).toHaveAttribute('src','/demo-mascot/money-0.webp');
  await page.waitForTimeout(1100);
  await expect(visible).toHaveAttribute('src','/demo-mascot/money-5.webp');
  await page.getByRole('button',{name:'Pause decorative motion'}).click();
  await expect(visible).toHaveAttribute('src','/demo-mascot/money-0.webp');
  await page.waitForTimeout(1100);
  await expect(visible).toHaveAttribute('src','/demo-mascot/money-0.webp');
  await page.emulateMedia({reducedMotion:'reduce'});
  await page.getByRole('button',{name:'Enable decorative motion'}).click();
  await page.waitForTimeout(1100);
  await expect(visible).toHaveAttribute('src','/demo-mascot/money-0.webp');
  await page.emulateMedia({reducedMotion:'no-preference'});
  await offscreen.scrollIntoViewIfNeeded();
  await expect(offscreen).toHaveAttribute('src','/demo-mascot/money-5.webp');
});

test('missing icon uses the original mark in its reserved slot; attribution is exact', async ({page}) => {
  await page.route('**/demo-mascot/icon.svg',route => route.abort());
  await page.goto('/tests/fixtures/brand.html');
  const mark = page.locator('#fallback .bank-monogram');
  await expect(mark).toBeVisible();
  const bounds = await mark.boundingBox();
  expect(bounds?.width).toBeLessThanOrEqual(42);
  expect(bounds?.height).toBeLessThanOrEqual(42);
  await expect(page.getByRole('link',{name:'Scrooge Mcduck',exact:true})).toHaveAttribute('href','https://icons8.com/icon/g9WlUmKRlfva/scrooge-mcduck');
  await expect(page.getByRole('link',{name:'Icons8',exact:true})).toHaveAttribute('href','https://icons8.com');
  for (const link of await page.locator('.asset-attribution a').all()) {
    await expect(link).toHaveAttribute('target','_blank');
    await expect(link).toHaveAttribute('rel','noopener noreferrer');
  }
});
