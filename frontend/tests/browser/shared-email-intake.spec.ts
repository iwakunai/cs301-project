import { test, expect } from '@playwright/test';
import { mkdirSync } from 'node:fs';

const fixture = '/tests/fixtures/shared-email.html';
for (const width of [1440,390]) {
  test(`shared email origin, independent filters, refusal notices and explicit refresh at ${width}px`, async ({page}) => {
    await page.setViewportSize({width,height:1000});
    await page.goto(fixture);
    await expect(page.getByRole('region',{name:'Receive client email'})).toContainText('crm@inbox.example.test');
    await expect(page.getByText('Received email ·',{exact:false})).toHaveCount(3);
    await expect(page.getByText('Staff-entered email note ·',{exact:false})).toHaveCount(1);
    const refused = page.getByRole('article').filter({has:page.getByRole('heading',{name:'Statement follow-up',exact:true})});
    await expect(refused.getByRole('list',{name:'Attachments not accepted'})).toBeVisible();
    await expect(refused.getByRole('list',{name:'Attachments not accepted'})).toContainText('statement.docx');
    await expect(refused.getByRole('button',{name:'Review linked documents'})).toHaveCount(0);
    const partial = page.getByRole('article').filter({has:page.getByRole('heading',{name:'Documents received',exact:true})});
    await partial.getByText('Read full source',{exact:false}).click();
    await expect(partial.getByRole('list',{name:'Attachments not accepted'})).toContainText('bad.pdf');
    await expect(partial.getByRole('button',{name:'Review linked documents'})).toBeVisible();
    await page.getByRole('combobox',{name:'Source channel'}).selectOption('received-email');
    await expect(page.getByRole('heading',{name:'Staff email note',exact:true})).toHaveCount(0);
    await expect(page.getByRole('heading',{name:'Older email',exact:true})).toHaveCount(0);
    await page.getByRole('textbox',{name:'Search interaction sources'}).fill('Statement');
    await page.getByRole('button',{name:/^Needs attention/}).click();
    await expect(page.getByRole('heading',{name:'Statement follow-up',exact:true})).toHaveCount(0);
    await expect(page.getByRole('heading',{name:'Statement processing failed',exact:true})).toBeVisible();
    await page.getByRole('button',{name:'Refresh interactions'}).click();
    await expect(page.getByRole('combobox',{name:'Source channel'})).toHaveValue('received-email');
    await expect(page.getByRole('textbox',{name:'Search interaction sources'})).toHaveValue('Statement');
    await expect(page.getByRole('button',{name:/^Needs attention/})).toHaveAttribute('aria-pressed','true');
    await page.getByRole('textbox',{name:'Search interaction sources'}).fill('no match');
    await page.getByRole('button',{name:'Clear filters',exact:true}).click();
    await expect(page.getByRole('combobox',{name:'Source channel'})).toHaveValue('all');
    await page.getByRole('button',{name:'Deliver another email'}).click();
    await expect(page.getByRole('heading',{name:'Newly received request',exact:true})).toHaveCount(0);
    await page.getByRole('button',{name:'Refresh interactions'}).click();
    await expect(page.getByRole('heading',{name:'Newly received request',exact:true})).toBeVisible();
    await expect(page.getByRole('status',{name:'Fixture email actions'})).toHaveText('AI calls: 0; note saves: 0');
    expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBe(true);
    mkdirSync('output/playwright/shared-email',{recursive:true});
    await page.screenshot({path:`output/playwright/shared-email/${width}.png`,fullPage:true});
  });
}

test('unavailable receiving has no advertised address or copy action',async({page})=>{
  await page.goto(fixture+'?disabled');
  const guide=page.getByRole('region',{name:'Receive client email'});
  await expect(guide).toContainText('Email receiving is not enabled.');
  await expect(guide).not.toContainText('crm@');
  await expect(guide.getByRole('button')).toHaveCount(0);
});

test('copy success and clipboard failure provide accessible guidance',async({page})=>{
  await page.goto(fixture);
  await page.evaluate(()=>Object.defineProperty(navigator,'clipboard',{configurable:true,value:{writeText:async(text:string)=>{(window as any).__copied=text;}}}));
  const guide=page.getByRole('region',{name:'Receive client email'});
  await guide.getByRole('button',{name:'Copy email address'}).click();
  await expect(guide.getByRole('status')).toHaveText('Email address copied.');
  expect(await page.evaluate(()=>(window as any).__copied)).toBe('crm@inbox.example.test');
  await page.evaluate(()=>Object.defineProperty(navigator,'clipboard',{configurable:true,value:{writeText:async()=>{throw new Error('Denied');}}}));
  await guide.getByRole('button',{name:'Copy email address'}).click();
  await expect(guide.getByRole('status')).toContainText('Select and copy the email address shown above.');
});

test('refresh preserves the captured note draft without saving or requesting AI',async({page})=>{
  await page.goto(fixture);
  await page.getByRole('button',{name:'Write a note',exact:true}).click();
  const dialog=page.getByRole('dialog');
  await dialog.getByRole('textbox',{name:'Interaction Title',exact:true}).fill('Keep this draft');
  await dialog.getByRole('textbox',{name:'Interaction Notes & Summary'}).fill('Please review the account details before our next meeting.');
  await dialog.getByRole('button',{name:'Close and keep draft'}).click();
  await page.getByRole('button',{name:'Refresh interactions'}).click();
  await page.getByRole('button',{name:'Write a note',exact:true}).click();
  await expect(dialog.getByRole('textbox',{name:'Interaction Title',exact:true})).toHaveValue('Keep this draft');
  await expect(dialog.getByRole('textbox',{name:'Interaction Notes & Summary'})).toHaveValue('Please review the account details before our next meeting.');
  await dialog.getByRole('button',{name:'Close and keep draft'}).click();
  await expect(page.getByRole('status',{name:'Fixture email actions'})).toHaveText('AI calls: 0; note saves: 0');
});
