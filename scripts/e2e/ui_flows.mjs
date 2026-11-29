// Headless Chrome (CDP over WebSocket, no npm packages) walkthrough of the UI against a scratch backend on :8790.
// Usage: node scripts/e2e/ui_flows.mjs <outDir> [chromePath]   (backend must already run on 127.0.0.1:8790; this script
// starts and removes its own vite dev server on :5290 and the temporary frontend/vite.e2e.config.mjs).
import { spawn } from 'node:child_process'
import { writeFileSync, mkdtempSync, mkdirSync, rmSync, existsSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join, dirname, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'

const OUT = resolve(process.argv[2] || './e2e-shots'); mkdirSync(OUT, { recursive: true })
const CHROME = process.argv[3] || '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome'
const FE = resolve(dirname(fileURLToPath(import.meta.url)), '../../frontend')
const API = 'http://127.0.0.1:8790', UI = 'http://127.0.0.1:5290/?text=1'
const sleep = (ms) => new Promise((r) => setTimeout(r, ms))
const cfg = join(FE, 'vite.e2e.config.mjs')
const api = async (m, p, b) => { if (!API.includes('8790')) throw new Error('refusing'); const r = await fetch(API + p, { method: m, headers: { 'content-type': 'application/json' }, body: b ? JSON.stringify(b) : undefined }); return r.status === 204 ? null : r.json().catch(() => null) }
const results = []   // {vp, flow, name, ok, detail}
let vp = ''

writeFileSync(cfg, `import { defineConfig } from 'vite'\nimport react from '@vitejs/plugin-react'\nexport default defineConfig({ plugins: [react()], server: { port: 5290, host: '127.0.0.1', strictPort: true, proxy: { '/api': 'http://127.0.0.1:8790' } } })\n`)
const vite = spawn('npx', ['vite', '--config', 'vite.e2e.config.mjs'], { cwd: FE, stdio: 'ignore' })
let chrome
const cleanup = () => { try { vite.kill() } catch {} try { chrome?.kill() } catch {} try { rmSync(cfg, { force: true }) } catch {} }
process.on('SIGINT', () => { cleanup(); process.exit(1) })

async function runViewport(W, H, port) {
  vp = `${W}x${H}`
  chrome = spawn(CHROME, ['--headless=new', `--remote-debugging-port=${port}`, '--no-first-run', '--disable-gpu', `--user-data-dir=${mkdtempSync(join(tmpdir(), 'ui-'))}`, 'about:blank'], { stdio: 'ignore' })
  let t; for (let i = 0; i < 60; i++) { try { t = await (await fetch(`http://127.0.0.1:${port}/json/list`)).json(); if (t.length) break } catch {} await sleep(250) }
  const ws = new WebSocket(t.find((x) => x.type === 'page').webSocketDebuggerUrl); await new Promise((r) => (ws.onopen = r))
  let id = 0; const pend = new Map(); let errors = []
  ws.onmessage = (m) => { const d = JSON.parse(m.data); if (d.id && pend.has(d.id)) { pend.get(d.id)(d); pend.delete(d.id) }
    if (d.method === 'Runtime.exceptionThrown') errors.push('EXC ' + (d.params.exceptionDetails.exception?.description || d.params.exceptionDetails.text).slice(0, 160))
    if (d.method === 'Runtime.consoleAPICalled' && d.params.type === 'error') errors.push('CONSOLE ' + d.params.args.map((a) => a.value || a.description).join(' ').slice(0, 160))
    if (d.method === 'Log.entryAdded' && d.params.entry.level === 'error') errors.push('LOG ' + d.params.entry.text + ' ' + (d.params.entry.url || '')) }
  const send = (method, params = {}) => new Promise((res) => { const i = ++id; pend.set(i, res); ws.send(JSON.stringify({ id: i, method, params })) })
  const js = async (e) => { const r = (await send('Runtime.evaluate', { expression: e, returnByValue: true, awaitPromise: true })).result; return r?.exceptionDetails ? 'JSERR ' + r.exceptionDetails.text : r?.result?.value }
  await send('Runtime.enable'); await send('Log.enable'); await send('Page.enable')
  await send('Emulation.setDeviceMetricsOverride', { width: W, height: H, deviceScaleFactor: 1, mobile: W < 600 })
  const shot = async (name) => { const m = (await send('Page.getLayoutMetrics')).result; const h = Math.min(Math.ceil(m.cssContentSize?.height ?? m.contentSize.height), 3200)
    const s = await send('Page.captureScreenshot', { format: 'png', captureBeyondViewport: true, clip: { x: 0, y: 0, width: W, height: h, scale: 1 } }); writeFileSync(join(OUT, `ui-${W}-${name}.png`), Buffer.from(s.result.data, 'base64')) }
  const q = JSON.stringify
  const ck = (flow, name, ok, detail = '') => { results.push({ vp, flow, name, ok: !!ok, detail: ok ? '' : String(detail).slice(0, 300) }); if (!ok) console.log(`  FAIL [${vp} ${flow}] ${name} :: ${String(detail).slice(0, 300)}`) }
  const text = () => js('document.body.innerText')
  const waitFor = async (expr, ms = 8000) => { const t0 = Date.now(); while (Date.now() - t0 < ms) { if (await js(`!!(${expr})`)) return true; await sleep(150) } return false }
  const click = (sel) => js(`(() => { const e = document.querySelector(${q(sel)}); if (!e) return 'NF'; e.click(); return 'ok' })()`)
  const clickText = (txt, scope = 'button') => js(`(() => { const b = [...document.querySelectorAll(${q(scope)})].find((x) => x.textContent.trim().toLowerCase().startsWith(${q(txt.toLowerCase())}) && x.offsetParent !== null); if (!b) return 'NF'; b.click(); return 'ok' })()`)
  const setVal = (sel, v) => js(`(() => { const e = document.querySelector(${q(sel)}); if (!e) return 'NF'; const proto = e.tagName === 'SELECT' ? HTMLSelectElement.prototype : HTMLInputElement.prototype; Object.getOwnPropertyDescriptor(proto, 'value').set.call(e, ${q(String(v))}); e.dispatchEvent(new Event('input', { bubbles: true })); e.dispatchEvent(new Event('change', { bubbles: true })); return 'ok' })()`)
  const setLabel = (label, v) => js(`(() => { const l = [...document.querySelectorAll('label')].find((x) => x.textContent.trim().startsWith(${q(label)})); const e = l?.querySelector('input'); if (!e) return 'NF'; Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value').set.call(e, ${q(String(v))}); e.dispatchEvent(new Event('input', { bubbles: true })); return 'ok' })()`)
  const menu = async () => { // narrow screens hide the left panel behind a toggle
    await js(`(() => { const t = document.querySelector('.setup-toggle'); if (t && getComputedStyle(t).display !== 'none' && t.getAttribute('aria-expanded') === 'false') t.click() })()`); await sleep(250) }
  const tab = async (name) => { await menu(); await clickText(name, '[role=tab]'); await sleep(250) }
  const section = async (name, want = true) => { await menu(); const on = await js(`(() => { const b = [...document.querySelectorAll('.menu-row')].find((x) => x.querySelector('.menu-name')?.textContent.trim() === ${q(name)}); return b ? b.getAttribute('aria-expanded') === 'true' : null })()`)
    if (on === null) return false; if (on !== want) { await js(`[...document.querySelectorAll('.menu-row')].find((x) => x.querySelector('.menu-name')?.textContent.trim() === ${q(name)}).click()`); await sleep(500) } return true }
  const body = (name) => js(`(() => { const r = [...document.querySelectorAll('.menu-row')].find((x) => x.querySelector('.menu-name')?.textContent.trim() === ${q(name)}); return r?.parentElement.querySelector('.menu-body')?.innerText ?? null })()`)
  const count = (name) => js(`(() => { const r = [...document.querySelectorAll('.menu-row')].find((x) => x.querySelector('.menu-name')?.textContent.trim() === ${q(name)}); return r?.querySelector('.menu-count')?.textContent ?? null })()`)
  const say = async (t) => {
    await js(`(() => { const d = document.querySelector('details.try'); if (d) d.open = true })()`)
    const ok = await setVal('input[aria-label="Type a message"]', t); if (ok === 'NF') return { err: 'no text box' }
    await sleep(120); await click('button[aria-label="Send text"]'); await sleep(350)
    await waitFor(`!/Working on it/.test(document.querySelector('.mic-hint')?.textContent || '')`, 15000); await sleep(700)
    return { bubble: await js(`document.querySelector('.bubble')?.innerText ?? ''`), summary: await js(`document.querySelector('.summary')?.innerText ?? ''`) }
  }
  const fresh = async () => { await api('DELETE', '/api/setup'); await api('POST', '/api/providers', { llm: 'rules' }); await send('Page.navigate', { url: UI }); await sleep(2200)
    await js(`(() => { const b = [...document.querySelectorAll('button')].find((x) => /not now/i.test(x.textContent)); if (b) b.click() })()`); await sleep(300) }
  const bad = async (flow, label = '') => { const t = await text(); const m = t.match(/undefined|NaN|\[object/g); ck(flow, `no undefined/NaN/[object] text ${label}`, !m, m && m.join(',')) }
  const flow = async (name, fn, allow = null) => { const e0 = errors.length; try { await fn() } catch (e) { ck(name, 'flow ran without script error', false, e.stack || e) } const errs = errors.slice(e0).filter((x) => !(allow && allow.test(x))); ck(name, 'zero console errors/exceptions' + (allow ? ' (excluding the deliberate 409)' : ''), errs.length === 0, errs.join(' | ')); try { await shot(name) } catch {} }
  const addSiteApi = async (n, mats = []) => { await api('POST', '/api/sites', { name: n }); for (const [m, u, o] of mats) await api('POST', '/api/materials', { site: n, name: m, unit: u, opening_stock: o }) }

  await flow('a-empty', async () => {
    await fresh()
    ck('a', 'empty-state card with Load demo data visible', await js(`!!document.querySelector('.phone .card.empty button')`))
    ck('a', 'empty state hint', /No sites yet/.test(await text()))
    await click('.phone .card.empty button'); await waitFor(`!document.querySelector('.phone .card.empty')`, 6000)
    ck('a', 'demo data loaded from the phone button (card gone)', await js(`!document.querySelector('.phone .card.empty')`))
    const s = await api('GET', '/api/setup'); ck('a', 'backend now has Tower A with 4 materials', s.sites.length === 1 && s.sites[0].materials.length === 4, JSON.stringify(s.sites.map((x) => x.name)))
    await tab('Setup'); await section('Sites'); ck('a', 'Sites count shows 1', (await count('Sites')) === '1', await count('Sites'))
    await bad('a')
  })

  await flow('b-setup', async () => {
    await fresh(); await tab('Setup'); await section('Sites')
    await setVal('input[aria-label="New site name"]', 'Block F'); await click('form button[type=submit]'); await waitFor(`/Block F/.test(document.body.innerText)`)
    ck('b', 'site Block F added', /Block F/.test(await body('Sites')), await body('Sites'))
    await section('Stock')
    await setVal('input[aria-label="Material name for Block F"]', 'Cement'); await setVal('select[aria-label="Unit for Block F"]', 'BAG'); await setVal('input[aria-label="Opening stock for Block F"]', '20')
    await js(`[...document.querySelectorAll('button')].find((b) => b.textContent.trim() === 'Add material').click()`); await sleep(700)
    const t1 = await body('Stock'); ck('b', 'material Cement BAG opening 20 listed', /Cement/.test(t1) && /BAG/.test(t1) && /opening 20/.test(t1), t1)
    await section('Sites'); await setVal('input[aria-label="New site name"]', 'Wing 2'); await click('form button[type=submit]'); await sleep(700)
    ck('b', 'second site Wing 2 added', /Wing 2/.test(await body('Sites')))
    await js(`document.querySelectorAll('button[aria-label="Edit coordinates"]')[0].click()`); await sleep(300)
    await setLabel('Latitude', '12.9'); await setLabel('Longitude', '77.5'); await setLabel('Radius', '150'); await clickText('Save'); await sleep(800)
    const s = (await api('GET', '/api/setup')).sites.find((x) => x.name === 'Block F'); ck('b', 'coordinates saved via pencil', s.lat === 12.9 && s.lng === 77.5 && s.radius_m === 150, JSON.stringify(s))
    ck('b', 'site row shows coordinates', /12\.9000, 77\.5000\s*·\s*150\s*m/.test(await body('Sites')), (await body('Sites')))
    await js(`document.querySelectorAll('button[aria-label="Edit coordinates"]')[0].click()`); await sleep(300)
    await setLabel('Latitude', '95'); await clickText('Save'); await sleep(300)
    ck('b', 'invalid latitude shows inline error', /Enter latitude/.test(await body('Sites')), await body('Sites'))
    await clickText('Cancel'); await sleep(200)
    await section('Stock'); await click('button[aria-label="Delete Cement at Block F"]'); await sleep(700)
    ck('b', 'material deleted with the cross', !(await api('GET', '/api/stock')).length)
    await section('Sites'); await click('button[aria-label="Delete site Wing 2"]'); await sleep(700)
    ck('b', 'site Wing 2 deleted', (await api('GET', '/api/setup')).sites.map((x) => x.name).join() === 'Block F')
    await bad('b')
  })

  await flow('c-text', async () => {
    await fresh(); await addSiteApi('Block F', [['Cement', 'BAG', 20], ['Steel', 'TON', 2]]); await send('Page.reload'); await sleep(2000)
    let r = await say('received 10 bags of cement at Block F'); ck('c', 'receipt reply', /10 bags of Cement received for Block F/.test(r.bubble), JSON.stringify(r))
    await tab('My Data'); await section('Current stock'); const cs = await body('Current stock')
    ck('c', 'Current stock shows Cement 30 BAG', /Cement[\s\S]*30\s*BAG/.test(cs), cs)
    r = await say('how much stock at Block F'); ck('c', 'overview reply', /Stock at Block F: Cement 30 bags, Steel 2 tons/.test(r.bubble), JSON.stringify(r))
    r = await say('how much cement and steel do we have'); console.log('  info [c] rules answer to "how much cement and steel do we have":', r.bubble)
    r = await say('how much stock do we have'); ck('c', 'overview without site', /Stock at Block F/.test(r.bubble), JSON.stringify(r))
    await bad('c')
  })

  await flow('d-checklist', async () => {
    await fresh(); await addSiteApi('Block F', [['Cement', 'BAG', 20]]); await send('Page.reload'); await sleep(2000)
    await tab('Setup'); await section('Checklist')
    await setVal('input[aria-label="New checklist item"]', 'Slab work'); await clickText('Add'); await sleep(600)
    ck('d', 'checklist item Slab work added', /Slab work/.test(await body('Checklist')), await body('Checklist'))
    await setVal('input[aria-label="New checklist item"]', 'Slab wrok'); await clickText('Add'); await sleep(600)
    ck('d', 'wrong item added', /Slab wrok/.test(await body('Checklist')))
    await click('button[aria-label="Remove checklist item Slab wrok"]'); await sleep(600)
    ck('d', 'wrong item deleted', !/Slab wrok/.test(await body('Checklist')), await body('Checklist'))
    await setVal('input[aria-label="New checklist item"]', 'Slab work'); await clickText('Add'); await sleep(500)
    ck('d', 'duplicate checklist item shows inline error', /already exists|exists/i.test(await body('Checklist')), await body('Checklist'))
    let r = await say('slab work at Block F is 60 percent done'); ck('d', 'status update completed', /60% done/.test(r.bubble), JSON.stringify(r))
    await tab('My Data'); await section('Progress'); const p = await body('Progress'); ck('d', 'Progress shows Slab work 60%', /Slab work/.test(p) && /60%/.test(p), p)
    ck('d', 'progress bar aria-valuenow 60', await js(`document.querySelector('[role=progressbar][aria-label^="Slab work"]')?.getAttribute('aria-valuenow') === '60'`))
    r = await say('slab work at Block F is 40 percent done'); ck('d', 'lowering rejected', /cannot go down/.test(r.bubble), JSON.stringify(r))
    await section('Progress'); await click('button[aria-label="Delete progress entry Slab work at Block F"]'); await sleep(300)
    await js(`[...document.querySelectorAll('.del-ask button')].find((b) => b.textContent.trim() === 'Yes')?.click()`); await sleep(800)
    ck('d', 'progress entry deleted', (await api('GET', '/api/status-items')).length === 0)
    ck('d', 'Progress shows empty state', /No progress yet/.test((await body('Progress')) || ''), await body('Progress'))
    await bad('d')
  }, /status of 409/)

  await flow('e-shortage', async () => {
    await fresh(); await addSiteApi('Block F', [['Cement', 'BAG', 20]]); await send('Page.reload'); await sleep(2000)
    let r = await say('need 30 bags of cement at Block F'); ck('e', 'shortage prompt', /Shortage at Block F/.test(r.bubble), JSON.stringify(r))
    ck('e', 'Raise to manager and Cancel buttons', await js(`!!document.querySelector('button[aria-label="Raise to manager"]') && !!document.querySelector('button[aria-label="Cancel"]')`))
    await shot('e-before-raise'); await click('button[aria-label="Raise to manager"]'); await sleep(1500)
    ck('e', 'raised chip on phone', await js(`!!document.querySelector('.raised-chip')`), await js(`document.querySelector('.bubble')?.innerText`))
    ck('e', 'bubble says raised to the manager', /raised to the manager/.test(await js(`document.querySelector('.bubble')?.innerText`) || ''), await js(`document.querySelector('.bubble')?.innerText`))
    await tab('My Data'); ck('e', 'Requisitions count is 1', (await count('Requisitions')) === '1', await count('Requisitions'))
    await section('Requisitions'); const rq = await body('Requisitions'); ck('e', 'Requisitions row shows PR ref, site, quantity, Raised to manager', /PR-\d+/.test(rq) && /Block F/.test(rq) && /10 bags? Cement/i.test(rq) && /Raised to manager/.test(rq), rq)
    ck('e', 'Requisitions quantity uses a plural unit (10 bags, not 10 bag)', /10 bags Cement/i.test(rq), rq)
    r = await say('need 30 bags of cement at Block F'); await click('button[aria-label="Cancel"]'); await sleep(1000)
    ck('e', 'cancel keeps one requisition', (await api('GET', '/api/purchase-requests')).length === 1)
    await bad('e')
  })

  await flow('f-attendance', async () => {
    await fresh(); await addSiteApi('Block F'); await addSiteApi('Wing 2'); await send('Page.reload'); await sleep(2000)
    ck('f', 'chip starts at Not checked in', /Not checked in/.test(await text()))
    let r = await say('check me in at Block F'); ck('f', 'check-in reply', /checked in at Block F/.test(r.bubble), JSON.stringify(r))
    ck('f', "chip 'Checked in at Block F'", /Checked in at Block F/.test(await text()), (await text()).slice(0, 300))
    r = await say('check me in at Wing 2'); ck('f', 'second check-in refused', /Already checked in at Block F/.test(r.bubble), JSON.stringify(r))
    r = await say('check me out of Block F'); ck('f', 'check-out reply', /checked out of Block F/.test(r.bubble), JSON.stringify(r))
    ck('f', 'chip back to Not checked in', /Not checked in/.test(await text()))
    await tab('My Data'); await section('Attendance'); const a = await body('Attendance')
    ck('f', 'Attendance: nobody on site, 2 records', /On site now \(0\)/.test(a) && (await js(`document.querySelectorAll('#menu-attendance li.rec').length`)) === 2, a.slice(0, 300))
    await click('#menu-attendance button[aria-label^="Delete attendance record"]'); await sleep(300)
    await js(`[...document.querySelectorAll('.del-ask button')].find((b) => b.textContent.trim() === 'Yes')?.click()`); await sleep(900)
    ck('f', 'deleting the check-out reopens the check-in in the Attendance list', /On site now \(1\)/.test((await body('Attendance')) || ''), (await body('Attendance')))
    ck('f', 'phone chip follows the deletion (Checked in at Block F)', /Checked in at Block F/.test(await js(`document.querySelector('.pchips')?.innerText ?? ''`)), await js(`document.querySelector('.pchips')?.innerText ?? ''`))
    await bad('f')
  })

  await flow('g-insights', async () => {
    await fresh(); await api('POST', '/api/demo-data'); await send('Page.reload'); await sleep(2000)
    await tab('My Data'); await section('Insights'); const t = await body('Insights')
    ck('g', 'forecast heading and 4 rows', /Stock forecast \(estimate\)/.test(t) && (await js(`document.querySelectorAll('.menu-body [aria-label="Stock forecast"] li').length`)) === 4, t.slice(0, 200))
    ck('g', 'demo history disclosed', /Includes demo history/.test(t))
    ck('g', 'level chips use text', /(Critical|Soon|OK)/i.test(t), t.slice(0, 300))
    await bad('g')
  })

  await flow('h-wipe-demo', async () => {
    await fresh(); await api('POST', '/api/demo-data'); await send('Page.reload'); await sleep(2000)
    await tab('Setup'); await section('Demo data'); await clickText('Wipe setup'); await sleep(300); await clickText('Confirm wipe'); await sleep(1000)
    ck('h', 'backend empty after wipe', (await api('GET', '/api/setup')).sites.length === 0)
    ck('h', 'phone shows the empty state again', await js(`!!document.querySelector('.phone .card.empty')`))
    await clickText('Load demo data'); await sleep(1000)
    ck('h', 'demo data loaded again', (await api('GET', '/api/setup')).sites.length === 1)
    await section('Sites'); ck('h', 'Sites list shows Tower A', /Tower A/.test(await body('Sites')))
    await bad('h')
  })

  await flow('i-sections', async () => {
    await fresh(); await api('POST', '/api/demo-data'); await send('Page.reload'); await sleep(2000)
    await say('need 30 bags of cement at Tower A'); await click('button[aria-label="Raise to manager"]'); await sleep(1000); await say('check me in at Tower A'); await say('slab work at Tower A is 60 percent done')
    for (const [tb, secs] of [['Setup', ['Sites', 'Stock', 'Checklist', 'Demo data']], ['My Data', ['Current stock', 'Requisitions', 'Attendance', 'Progress', 'Insights', 'Recent activity', 'Reset transactions']]]) {
      await tab(tb)
      for (const s of secs) {
        await section(s, false); await section(s, true); const b = await body(s)
        ck('i', `${tb}/${s} opens with content`, b && b.trim().length > 0, b)
        ck('i', `${tb}/${s} has no undefined/NaN/[object]`, !/undefined|NaN|\[object/.test(b || ''), b)
        await section(s, false); ck('i', `${tb}/${s} collapses`, (await body(s)) === null)
      }
    }
    await tab('My Data'); await section('Recent activity'); ck('i', 'Recent activity shows intents', /material issue|attendance in|status update/i.test(await body('Recent activity')), await body('Recent activity'))
    await section('Recent activity', false); await bad('i', 'whole page')
  })

  await flow('j-sitegroups', async () => {
    await fresh(); await api('POST', '/api/demo-data'); await addSiteApi('Block F', [['Cement', 'BAG', 5]]); await send('Page.reload'); await sleep(2000)
    await tab('My Data'); await section('Current stock')
    const groups = await js(`document.querySelectorAll('#menu-current-stock section.group').length`); ck('j', 'one block per site (2)', groups === 2, groups)
    await js(`document.querySelectorAll('#menu-current-stock .group-btn').forEach((b) => { if (b.getAttribute('aria-expanded') === 'false') b.click() })`); await sleep(300)
    const opened = await js(`[...document.querySelectorAll('#menu-current-stock section.group')].every((g) => !g.querySelector('.group-body').hidden)`); ck('j', 'both blocks expand', opened)
    await js(`document.querySelectorAll('#menu-current-stock .group-btn').forEach((b) => b.click())`); await sleep(300)
    const col = await js(`[...document.querySelectorAll('#menu-current-stock section.group')].map((g) => g.innerText.replace(/\\s+/g, ' ').trim())`)
    ck('j', 'collapsed block shows only the site name (and count)', col.length === 2 && col.every((t) => /^(Tower A|Block F)( \d+)?$/.test(t)), JSON.stringify(col))
    await shot('j-collapsed')
    await section('Current stock', false); await section('Current stock', true)
    ck('j', 'collapse state persists across section reopen', (await js(`[...document.querySelectorAll('#menu-current-stock .group-body')].every((b) => b.hidden)`)))
    await tab('Setup'); await section('Stock'); const stockGroups = await js(`document.querySelectorAll('#menu-stock section.group').length`); ck('j', 'Setup > Stock has per-site blocks (2)', stockGroups === 2, stockGroups)
    await bad('j')
  })

  const horiz = await js('document.documentElement.scrollWidth - document.documentElement.clientWidth')
  ck('layout', 'no horizontal page scroll', horiz <= 1, horiz)
  ws.close(); chrome.kill()
}

try {
  for (let i = 0; i < 80; i++) { try { await fetch('http://127.0.0.1:5290/'); break } catch { await sleep(300) } }
  await runViewport(1440, 900, 9341)
  await runViewport(390, 844, 9342)
} finally { cleanup() }
const fails = results.filter((r) => !r.ok)
console.log(`\nUI checks: ${results.length - fails.length} passed, ${fails.length} failed`)
for (const v of ['1440x900', '390x844']) console.log(`  ${v}: ${results.filter((r) => r.vp === v && r.ok).length} passed, ${results.filter((r) => r.vp === v && !r.ok).length} failed`)
console.log(`config removed: ${!existsSync(cfg)}`)
process.exit(fails.length ? 1 : 0)
