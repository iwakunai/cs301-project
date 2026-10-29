import { test, expect } from '@playwright/test';
import AxeBuilder from '@axe-core/playwright';
import { mkdirSync, writeFileSync } from 'node:fs';

test('normal production artifact includes approved artwork and renders at five viewport sizes', async ({browser}) => {
  test.skip(process.env.PRODUCTION_CHECK !== '1','Run explicitly against the default production preview, not the demo server.');
  const observations = [];
  for (const [width,height] of [[1920,1080],[1440,900],[1280,800],[768,1024],[390,844]]) {
    const context = await browser.newContext({viewport:{width,height},reducedMotion:'reduce'});
    const page = await context.newPage();
    const requests: string[]=[];
    page.on('request',request => requests.push(request.url()));
    await page.addInitScript(() => {
      (window as any).__observations={largestContentfulPaintMs:null,layoutShiftSum:0};
      new PerformanceObserver(list => {
        for (const entry of list.getEntries()) (window as any).__observations.largestContentfulPaintMs=entry.startTime;
      }).observe({type:'largest-contentful-paint',buffered:true});
      new PerformanceObserver(list => {
        for (const entry of list.getEntries() as any[]) if (!entry.hadRecentInput) (window as any).__observations.layoutShiftSum+=entry.value;
      }).observe({type:'layout-shift',buffered:true});
    });
    await page.goto(process.env.FRONTEND_URL || 'http://localhost:3101');
    await expect(page.getByRole('heading',{name:'Sign in to your workspace'})).toBeVisible();
    await expect(page.locator('img[src="/scrooge/icon.svg"]')).toBeVisible();
    const sticker=page.locator('img[src="/scrooge/money-0.webp"]');
    await expect(sticker).toHaveCount(1);
    if(width>=640) await expect(sticker).toBeVisible();
    else await expect(sticker).toBeHidden(); // Existing compact login deliberately omits the illustration panel.
    expect(await page.locator('img[src="/scrooge/icon.svg"]').evaluate((image:HTMLImageElement)=>image.complete && image.naturalWidth>0)).toBe(true);
    await page.waitForTimeout(500);
    expect(requests.some(url => url.includes('/demo-mascot/'))).toBe(false);
    const fixture=await page.request.get('/tests/fixtures/feedback.html');
    expect(await fixture.text()).not.toContain('/tests/fixtures/feedback.tsx');
    expect(requests.every(url => new URL(url).hostname==='localhost' || new URL(url).hostname==='127.0.0.1')).toBe(true);
    expect(await page.evaluate(() => document.documentElement.scrollWidth<=innerWidth+1)).toBe(true);
    const result = await new AxeBuilder({page}).withTags(['wcag2a','wcag2aa','wcag21aa','wcag22aa']).analyze();
    expect(result.violations.map(violation => violation.id)).toEqual([]);
    observations.push({width,height,metrics:await page.evaluate(() => ({...(window as any).__observations,
      paints:performance.getEntriesByType('paint').map(entry => ({name:entry.name,startTimeMs:entry.startTime})),
      resources:performance.getEntriesByType('resource').map(entry => ({name:new URL(entry.name).pathname,durationMs:entry.duration,encodedBodySize:(entry as PerformanceResourceTiming).encodedBodySize}))
    }))});
    await context.close();
  }
  mkdirSync('output/playwright',{recursive:true});
  writeFileSync('output/playwright/production-observations.json',JSON.stringify({scope:'Five cold browser contexts; local unthrottled preview login only; not field Core Web Vitals, INP, load or AWS acceptance',observations},null,2));
});
