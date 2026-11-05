import { test, expect } from '@playwright/test';
import { mkdirSync } from 'node:fs';
import { createHash } from 'node:crypto';

const bytes = Buffer.from('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+a9WQAAAAASUVORK5CYII=', 'base64');
for (const width of [1440, 390, 320]) {
  test(`document upload hashes source, uses private S3 and finalizes at ${width}px`, async ({page}) => {
    await page.setViewportSize({width, height: 900});
    let completed = false; let registrations = 0; let puts = 0;
    await page.route('**/api/v1/**', async route => {
      const path = new URL(route.request().url()).pathname;
      if (path.endsWith('/evidence-uploads')) {
        registrations++;
        expect(route.request().postDataJSON().sha256).toBe(createHash('sha256').update(bytes).digest('hex'));
        return route.fulfill({json: {evidenceId: 'synthetic-evidence', jobId: 'synthetic-job', uploadMode: 'S3_PRESIGNED',
          directUploadUrl: 'https://crm-evidence.s3.ap-southeast-1.amazonaws.com/originals/synthetic',
          completionUrl: '/api/v1/uploads/synthetic-evidence/complete', requiredHeaders: {'Content-Type':'image/png'}, expiresInSeconds:300}});
      }
      if (path.endsWith('/complete')) return completed ? route.fulfill({json:{id:'synthetic-evidence',uploadStatus:'UPLOADED',uploadedAt:'2026-11-05T00:00:00Z'}})
        : route.fulfill({status:404,json:{detail:{code:'ORIGINAL_UNAVAILABLE',message:'Synthetic original not yet uploaded.'}}});
      throw new Error(`Unexpected application request: ${path}`);
    });
    await page.route('https://crm-evidence.s3.ap-southeast-1.amazonaws.com/**', async route => {
      expect(route.request().headers().authorization).toBeUndefined();
      expect(route.request().headers().cookie).toBeUndefined();
      expect(route.request().postDataBuffer()).toEqual(bytes);
      puts++; completed = true;
      return route.fulfill({status:200,headers:{'x-amz-version-id':'synthetic-version','Access-Control-Allow-Origin':'*'}});
    });
    await page.goto('/tests/fixtures/textract-upload.html');
    await page.locator('input[type=file]').setInputFiles({name:'synthetic-passport.png',mimeType:'image/png',buffer:bytes});
    await expect(page.getByRole('dialog')).toContainText('synthetic-passport.png');
    await expect(page.locator('html')).toHaveJSProperty('scrollWidth', width);
    await page.getByRole('dialog').evaluate(element => { element.scrollTop = 0; });
    mkdirSync('output/playwright/textract',{recursive:true});
    await page.screenshot({path:`output/playwright/textract/upload-${width}.png`,fullPage:true});
    await page.getByRole('dialog').getByRole('button',{name:'Upload document',exact:true}).press('Enter');
    await expect(page.getByRole('status', {name:'Saved original count'})).toContainText('Saved originals: 1');
    expect(registrations).toBe(1); expect(puts).toBe(1);
  });
}
