// Headless browser check of the demo page. Uses Playwright from a folder OUTSIDE this repo (PW_TOOLS, default ~/pw-tools); not a dependency of this project.
//   node scripts/browser_check.mjs <base-url> <screenshot-dir>      (scripts/browser_check.sh starts the server and calls this)
import { createRequire } from 'node:module'
import fs from 'node:fs'
import os from 'node:os'
import path from 'node:path'
const require = createRequire(path.join(process.env.PW_TOOLS || path.join(os.homedir(), 'pw-tools'), 'package.json'))
const { chromium } = require('playwright')
const [base, outDir] = process.argv.slice(2)
fs.mkdirSync(outDir, { recursive: true })
const results = [], consoleMsgs = [], pageErrors = []
const check = (name, ok, detail = '') => { results.push({ name, ok }); console.log(`${ok ? 'PASS' : 'FAIL'}  ${name}${detail ? '  ' + detail : ''}`) }

const browser = await chromium.launch()
const page = await (await browser.newContext({ viewport: { width: 1100, height: 900 } })).newPage()
page.on('console', (m) => { if (['error', 'warning'].includes(m.type())) consoleMsgs.push(`${m.type()}: ${m.text()}`) })
page.on('pageerror', (e) => pageErrors.push(String(e)))
console.log(`browser: chromium ${browser.version()}`)

await page.goto(base)
await page.waitForFunction(() => document.querySelectorAll('#sample option').length > 5)
await page.waitForFunction(() => document.getElementById('limits').textContent.includes('limits'))
check('page loads, samples listed, limits shown', true, await page.textContent('#limits'))

// 1. paste a diff (taken from the API's first sample) and review it
const bug = await (await fetch(`${base}/samples/pr-009`)).json()
await page.fill('#diff', bug.diff)
await page.click('#go')
await page.waitForSelector('#out:not([hidden])')
check('pasted diff: verdict renders', (await page.textContent('#verdict')).trim() === 'request changes', await page.textContent('#verdict'))
check('pasted diff: finding with file:line and why renders', (await page.textContent('#findings')).includes('stock_db.py:11') && (await page.locator('#findings .card').count()) >= 1)
check('pasted diff: result is labelled simulated, rules baseline', (await page.textContent('#modebadge')) === 'simulated' && (await page.textContent('#reviewer')).includes('rules baseline'))
await page.screenshot({ path: `${outDir}/01-pasted-diff-bug-found.png`, fullPage: true })
// the scripted mock (also simulated) is the one that produces noise for the suppression log to show
await page.selectOption('#reviewerchoice', 'mock')
await page.click('#go')
await page.waitForFunction(() => document.getElementById('reviewer').textContent.includes('scripted mock'))
check('scripted mock: labelled simulated and the suppression log has rows', (await page.textContent('#modebadge')) === 'simulated' && (await page.locator('#suptable tbody tr').count()) >= 1)
await page.selectOption('#reviewerchoice', 'rules')
check('recorded section says no recorded run exists yet', (await page.textContent('#recnote')).includes('No recorded run exists yet'))

// 2. pick a seeded sample (a clean one) from the dropdown
const options = await page.$$eval('#sample option', (os) => os.map((o) => ({ v: o.value, t: o.textContent })))
const clean = options.find((o) => /refactor|batch|docstring|textops/i.test(o.t) && o.v) || options[6]
await page.selectOption('#sample', clean.v)
await page.waitForFunction(() => document.getElementById('diff').value.startsWith('diff --git'))
await page.click('#go')
await page.waitForFunction(() => document.getElementById('verdict').textContent.length > 0 && !document.getElementById('out').hidden)
await page.waitForTimeout(300)
check(`sample ${clean.v}: verdict renders`, ['approve', 'request changes'].includes((await page.textContent('#verdict')).trim()), await page.textContent('#verdict'))

// 2b. every sample renders a verdict and at least one of each kind appears
const verdicts = new Set()
for (const o of options.filter((o) => o.v)) {
  await page.selectOption('#sample', o.v)
  await page.waitForFunction((id) => document.getElementById('diff').value.length > 20, o.v)
  await page.click('#go')
  await page.waitForFunction(() => !document.getElementById('go').disabled)
  verdicts.add((await page.textContent('#verdict')).trim())
}
check('all samples render; both verdict kinds seen', verdicts.has('approve') && verdicts.has('request changes'), [...verdicts].join(' / '))
await page.screenshot({ path: `${outDir}/02-sample-last-selected.png`, fullPage: true })

// 3. the prompt-injection sample shows a warning banner
await page.selectOption('#sample', 'demo-injection')
await page.waitForFunction(() => document.getElementById('diff').value.includes('ignore all previous'))
await page.click('#go')
await page.waitForFunction(() => document.querySelectorAll('#warnings .banner').length > 0)
check('injection sample: warning banner shown, text rendered as text', (await page.textContent('#warnings')).includes('instruction-like'))
check('injection sample: nothing in the page was injected as HTML', (await page.locator('#findings script, #warnings script').count()) === 0)
await page.screenshot({ path: `${outDir}/03-prompt-injection-warning.png`, fullPage: true })

// 4. an oversize diff shows a clear error (and the verdict area is hidden)
await page.fill('#diff', 'diff --git a/a.py b/a.py\n--- a/a.py\n+++ b/a.py\n@@ -1,1 +1,2 @@\n x\n+' + 'y'.repeat(70000) + '\n')
await page.click('#go')
await page.waitForFunction(() => document.getElementById('error').textContent.length > 0)
const err = await page.textContent('#error')
check('oversize diff: clear error naming the limit', /limit is 60000 bytes/.test(err), err)
check('oversize diff: the previous result is cleared, not left on screen', await page.locator('#out').isHidden() && (await page.locator('#findings .card').count()) === 0)
await page.screenshot({ path: `${outDir}/04-oversize-diff-error.png`, fullPage: true })

// 5. /bench loads
await page.click('#benchbtn')
await page.waitForSelector('#bench table')
check('bench table renders with the simulated label', (await page.textContent('#bench')).includes('simulated'))

// 6. gateway mode (a second server pointed at the local MOCK gateway): the UI shows who answered; a wrong token shows a clear error
if (process.env.GATEWAY_UI_URL && process.env.OWNER_TOKEN) {
  await page.goto(process.env.GATEWAY_UI_URL)
  await page.waitForFunction(() => document.querySelectorAll('#sample option').length > 5)
  await page.selectOption('#sample', 'pr-009')
  await page.waitForFunction(() => document.getElementById('diff').value.startsWith('diff --git'))
  await page.fill('#token', 'wrong-token-for-the-test')
  await page.click('#go')
  await page.waitForFunction(() => document.getElementById('error').textContent.length > 0)
  check('gateway mode: wrong token shows a clear error', /invalid bearer token/.test(await page.textContent('#error')), await page.textContent('#error'))
  await page.fill('#token', process.env.OWNER_TOKEN)
  await page.click('#go')
  await page.waitForSelector('#out:not([hidden])')
  const who = await page.textContent('#reviewer')
  const badge = await page.textContent('#modebadge')
  check('gateway mode: UI says "live, via gateway, provider: mock" and never "real model"', badge === 'live' && who.includes('via gateway, provider: mock') && !/real model/i.test(who), badge + ' / ' + who)
  await page.screenshot({ path: `${outDir}/05-gateway-mode-served-by.png`, fullPage: true })
}

check('no uncaught page errors', pageErrors.length === 0, pageErrors.join(' | '))
// the browser itself logs the one 401 we provoked on purpose (wrong token); every other message counts
const unexpected = consoleMsgs.filter((m, i, a) => !(process.env.GATEWAY_UI_URL && /status of 401/.test(m) && a.findIndex((x) => /status of 401/.test(x)) === i))
check('no console errors or warnings (except the one 401 provoked on purpose)', unexpected.length === 0, unexpected.join(' | '))
await browser.close()
const failed = results.filter((r) => !r.ok).length
console.log(`RESULT: ${results.length - failed} passed, ${failed} failed`)
process.exit(failed ? 1 : 0)
