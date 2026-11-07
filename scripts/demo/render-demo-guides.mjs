// Render portable demo documentation; use an installed marked package.
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
const { marked } = await import(process.env.MARKED_MODULE ? pathToFileURL(process.env.MARKED_MODULE).href : 'marked');
const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..', '..');
const pack = fs.existsSync(path.join(root, 'demo-pack')) ? 'demo-pack' : 'Scrooge-CRM-Demo-Pack';
const folder = path.join(root, pack, '08-demo-guides');
fs.mkdirSync(folder, {recursive: true});
// Guides live in topic folders under docs/ (the first match wins; archive and receipts are searched last).
function indexDocs(dir, found = new Map()) {
  for (const entry of fs.readdirSync(dir, {withFileTypes: true}).sort((a, b) => (a.name === 'archive') - (b.name === 'archive'))) {
    const full = path.join(dir, entry.name);
    if (entry.isDirectory() && entry.name !== 'screenshots') indexDocs(full, found);
    else if (entry.isFile() && !found.has(entry.name)) found.set(entry.name, full);
  }
  return found;
}
const docFiles = indexDocs(path.join(root, 'docs'));
const guides = ['PROJECT-DEMO-PLAN-15-MINUTES', 'INPUTS-AND-KYC-TEST-MATRIX', 'AWS-MIGRATION',
  'DEMO-RUNBOOK', 'DEMO-DATA-RESET', 'TEST-EVIDENCE', 'ARCHITECTURE-IMPLEMENTATION-CHECKPOINT',
  'IMPLEMENTATION-ISSUE-REGISTER', 'F4-IMPLEMENTATION-UPDATE', 'F5-IMPLEMENTATION-UPDATE', 'F6-IMPLEMENTATION-UPDATE', 'FOLLOW-UP-TASKS-WALKTHROUGH'];
const style = 'body{font:17px/1.65 system-ui;color:#1e2b43;max-width:1120px;margin:35px auto;padding:0 24px}h1{font-size:34px;line-height:1.2}h2{margin-top:40px;border-bottom:1px solid #dbe2ec;padding-bottom:8px}h3{margin-top:26px}a{color:#2054ae}table{border-collapse:collapse;width:100%;font-size:15px;display:block;overflow:auto;margin:22px 0}td,th{border:1px solid #d3ddea;padding:11px;vertical-align:top;min-width:130px}th{background:#eef3fa;text-align:left}code{background:#f2f4f7;padding:2px 5px;overflow-wrap:anywhere}pre{background:#f2f4f7;padding:18px;overflow:auto}nav{padding:16px;background:#eef3fa;border-radius:10px}img{max-width:100%}';
for (const name of guides) {
  if (!docFiles.has(name + '.md')) continue;
  let source = fs.readFileSync(docFiles.get(name + '.md'), 'utf8');
  source = source.replace(/\[([^\]]+)\]\(([^)]+)\)/g, (original, label, target) => {
    const base = path.basename(target, '.md');
    if (guides.includes(base)) return `[${label}](${base}.html)`;
    if (target.startsWith('http')) return original;
    // Code paths belong to the application checkout, not this data-only ZIP.
    return `${label} (repository reference: \`${target}\`)`;
  });
  fs.writeFileSync(path.join(folder, name + '.md'), source);
  fs.writeFileSync(path.join(folder, name + '.html'), '<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>' + name + '</title><style>' + style + '</style><body><nav><a href="../INDEX.html">Demo inputs and recordings</a> · <a href="PROJECT-DEMO-PLAN-15-MINUTES.html">15-minute plan</a> · <a href="INPUTS-AND-KYC-TEST-MATRIX.html">KYC test matrix</a> · <a href="AWS-MIGRATION.html">AWS migration</a></nav>' + marked.parse(source) + '</body></html>');
}
const acceptance = path.join(root, 'docs', 'archive', 'local-acceptance');
if (fs.existsSync(acceptance)) {
  const output = path.join(folder, 'local-acceptance');
  fs.mkdirSync(output, {recursive: true});
  for (const entry of fs.readdirSync(acceptance, {withFileTypes: true})) {
    if (entry.isFile() && /\.(json|xml|md|html)$/.test(entry.name)) fs.copyFileSync(path.join(acceptance, entry.name), path.join(output, entry.name));
  }
  const screenshots = path.join(acceptance, 'screenshots');
  if (fs.existsSync(screenshots)) fs.cpSync(screenshots, path.join(output, 'screenshots'), {recursive: true});
}
for (const name of ['Local-KYC-Demo-Receipt.json', 'Local-Client-Chat-Browser-Receipt.json',
  'Local-Client-Chat-Simulator.png', 'Demo-Reset-Receipt.json', 'Demo-Real-Media-Review.json', 'F5-Runtime-Acceptance-Receipt.json']) {
  const source = docFiles.get(name);
  if (source) fs.copyFileSync(source, path.join(folder, name));
}
console.log(JSON.stringify({renderedGuides: guides.length, output: folder}));
