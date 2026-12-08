import fs from 'node:fs';
import path from 'node:path';
import {createRequire} from 'node:module';
import {spawnSync} from 'node:child_process';
import {fileURLToPath} from 'node:url';

const args = Object.fromEntries(process.argv.slice(2).reduce((out, value, i, all) => {
  if (i % 2 === 0) out.push([value, all[i + 1]]);
  return out;
}, []));
const script = path.join(path.dirname(fileURLToPath(import.meta.url)), 'visual_review.py');
const checked = spawnSync('python3', [script, 'validate-config', '--config', args['--config'] || ''], {encoding:'utf8'});
if (checked.status !== 0 || !args['--artifacts']) {
  process.stderr.write('BLOCKED: invalid configuration or missing artifact directory\n');
  process.exit(2);
}
const config = JSON.parse(checked.stdout);
const root = path.resolve(args['--artifacts']);
function safe(name) {
  const dest = path.resolve(root, name);
  if (!dest.startsWith(root + path.sep)) throw new Error('unsafe path');
  let item = dest;
  while (item !== path.dirname(item)) {
    try {
      if (fs.lstatSync(item).isSymbolicLink()) throw new Error('symlink');
    } catch (error) {
      if (error.code !== 'ENOENT') throw error;
    }
    item = path.dirname(item);
  }
  return dest;
}
let browser;
for (const event of ['SIGTERM','SIGINT']) process.on(event, async () => { await browser?.close(); process.exit(2); });
const coverage = [];
const diagnostics = [];
let blocked = false;
try {
  safe('capture.json');
  if (fs.existsSync(safe('capture.json'))) throw new Error('capture exists');
  fs.mkdirSync(safe(config.screenshot_dir), {recursive:true});
  const require = createRequire(path.join(process.cwd(), 'package.json'));
  const {chromium} = require(process.env.PLAYWRIGHT_MODULE || 'playwright');
  browser = await chromium.launch({channel:process.env.VISUAL_REVIEW_BROWSER_CHANNEL || 'chrome', headless:true});
  for (const route of config.routes) for (const state of route.states) for (const viewport of config.viewports) {
    const row = {route:route.id,state:state.id,viewport:viewport.id,status:'BLOCKED',viewed:false,notes:'Browser check unavailable'};
    row.requested_path=route.path;
    let context;
    let page;
    try {
      context = await browser.newContext({viewport:{width:viewport.width,height:viewport.height},storageState:process.env.VISUAL_REVIEW_STORAGE_STATE || undefined});
      page = await context.newPage();
      page.setDefaultTimeout(5000);
      const response = await page.goto(new URL(route.path, config.base_url).href,{waitUntil:'domcontentloaded',timeout:15000});
      row.final_path=new URL(page.url()).pathname;
      if (new URL(page.url()).origin !== new URL(config.base_url).origin || row.final_path !== new URL(route.path,config.base_url).pathname) throw new Error('unexpected destination');
      if (!response || !response.ok()) throw new Error('route unavailable');
      await page.locator(state.ready_selector).waitFor({state:'visible'});
      await page.evaluate(() => document.fonts.ready);
      row.status='PASSED'; row.notes='Captured; visual inspection required';
      for (const action of state.actions || []) {
        const target = page.locator(action.selector);
        if (action.type === 'click') await target.click();
        else if (action.type === 'hover') await target.hover();
        else if (action.type === 'press') await target.press(action.key || 'Tab');
        else await target.waitFor({state:action.type === 'expect_visible' ? 'visible' : 'hidden'});
      }
    } catch {
      if (row.status === 'PASSED') { row.status='FAILED'; row.notes='Declared interaction failed; inspect screenshot'; row.critical_flow_failed=true; }
      else blocked=true;
    }
    if (page) {
      try {
        row.final_path=new URL(page.url()).pathname;
        const destination = config.routes.find(item => item.id === (state.final_route || route.id));
        if (new URL(page.url()).origin !== new URL(config.base_url).origin || row.final_path !== new URL(destination.path,config.base_url).pathname) throw new Error('unexpected destination');
        const info = await page.evaluate(() => ({viewport:innerWidth,scrollWidth:document.documentElement.scrollWidth,headings:[...document.querySelectorAll('h1,h2,h3,h4,h5,h6')].map(el=>({level:Number(el.tagName[1]),width:Math.round(el.getBoundingClientRect().width)})),focusTag:document.activeElement?.tagName}));
        diagnostics.push({route:route.id,state:state.id,viewport:viewport.id,...info});
        if (info.scrollWidth > viewport.width + 1) { row.major_layout_defect=true; row.notes+='; horizontal overflow measured'; }
        const name = `${config.screenshot_dir}/${route.id}-${state.id}-${viewport.id}.png`;
        if (fs.existsSync(safe(name))) throw new Error('evidence exists');
        const screenshot=await page.screenshot({fullPage:true,animations:'disabled',mask:[page.locator('input[type=password]'),...config.mask_selectors.map(selector=>page.locator(selector))]});
        fs.writeFileSync(safe(name),screenshot,{flag:'wx'});
        row.screenshot=name;
      } catch {row.status='BLOCKED';row.notes='Screenshot unavailable';blocked=true;}
    }
    coverage.push(row);
    await context?.close();
  }
} catch {blocked=true;}
finally {await browser?.close();}
try {
  fs.mkdirSync(root,{recursive:true});
  fs.writeFileSync(safe('capture.json'),JSON.stringify({coverage,diagnostics,blocked},null,2)+'\n',{flag:'wx'});
} catch {blocked=true;}
process.stdout.write(JSON.stringify({captured:coverage.filter(r=>r.screenshot).length,blocked,visualInspectionRequired:true})+'\n');
process.exitCode=blocked ? 2 : coverage.some(r=>r.status==='FAILED'||r.major_layout_defect) ? 1 : 0;
