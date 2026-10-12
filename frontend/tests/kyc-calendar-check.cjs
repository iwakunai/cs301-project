// Run inside the frontend build image; exercises the actual UI function.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const ts = require('typescript');
const source = fs.readFileSync('src/features/kyc/KycTab.tsx', 'utf8');
const implementation = source.match(/function policyDate[\s\S]+?(?=\ninterface KycTabProps)/)[0];
const javascript = ts.transpileModule(implementation, { compilerOptions: { target: ts.ScriptTarget.ES2022 } }).outputText;
const realDate = Date;
let checks = 0;
for (const [instant, expected] of [
  ['2026-10-07T16:01:00Z', '2026-11-07'], // UTC previous day, Singapore October 8.
  ['2026-10-08T15:59:00Z', '2026-11-07'],
  ['2026-10-08T16:01:00Z', '2026-11-08'],
  ['2028-02-28T16:01:00Z', '2028-03-30'] // Leap-day arithmetic.
]) {
  class FixedDate extends realDate {
    constructor(...args) { super(...(args.length ? args : [instant])); }
  }
  const context = vm.createContext({ Date: FixedDate, Intl });
  vm.runInContext(javascript, context);
  assert.equal(context.policyDate('HIGH'), expected);
  assert.equal(context.policyDate('LOW', { LOW: 30, MEDIUM: 90, HIGH: 30 }), expected);
  checks += 2;
}
console.log(`${checks} actual KYC calendar checks passed; host TZ=${process.env.TZ || 'default'}`);
