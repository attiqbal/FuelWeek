// End-to-end test of the Shop tab in a real browser against a running API.
//
//   APP_URL=http://localhost:8081 API_URL=http://localhost:8010 node tests/e2e/shop.e2e.mjs
//
// Needs the web build served at APP_URL (npx expo export --platform web, then any static server,
// with EXPO_PUBLIC_API_URL set to API_URL at export time) and Playwright (npx playwright).
// CHROME=/path/to/chrome uses an installed Chrome instead of Playwright's own browser.
import { mkdirSync } from 'node:fs';
import { createRequire } from 'node:module';

const require = createRequire(import.meta.url);
let pw;
try { pw = require('playwright'); } catch { pw = require(process.env.PLAYWRIGHT_PATH || 'playwright'); }
const APP = process.env.APP_URL || 'http://localhost:8081';
const API = process.env.API_URL || 'http://localhost:8010';
const OUT = process.env.OUT || 'e2e-out';
mkdirSync(OUT, { recursive: true });

const browser = await pw.chromium.launch({ executablePath: process.env.CHROME || undefined });
const log = (...a) => console.log('  ✓', ...a);
let step = 0;
const shot = (page, name) => page.screenshot({ path: `${OUT}/${String(++step).padStart(2, '0')}-${name}.png`, fullPage: true });

async function signUp(ctx, who, weight) {
  const page = await ctx.newPage();
  page.on('pageerror', (e) => console.error(`[${who}] page error:`, e.message));
  await page.goto(APP);
  await page.getByTestId('age').fill('34');
  await page.getByTestId('height').fill('170');
  await page.getByTestId('weight').fill(String(weight));
  await page.getByTestId('save-profile').click();
  await page.getByTestId('tab-plan').waitFor();
  const token = await page.evaluate(() => localStorage.getItem('fuelweek.token'));
  return { page, token };
}

const ticks = (page) => page.locator('[role="checkbox"]');
async function itemState(page, label) {
  const box = page.locator(`[role="checkbox"][aria-label^="${label}"]`).first();
  return box.getAttribute('aria-checked');
}

try {
  // ---- person A makes a plan and opens the list
  const ctxA = await browser.newContext({ permissions: ['clipboard-read', 'clipboard-write'] });
  const A = await signUp(ctxA, 'A', 72);
  await A.page.getByTestId('tab-plan').click();
  await A.page.getByTestId('start-trial').click();
  await A.page.getByTestId('make-plan').click();
  await A.page.getByText(/^Week of /).waitFor({ timeout: 60000 });
  log('A made a plan');
  await A.page.getByTestId('shopping').click();
  await A.page.getByText(/^Shopping, week of /).waitFor();
  const n = await ticks(A.page).count();
  if (n < 10) throw new Error(`only ${n} items on the list`);
  log(`A's list has ${n} items from the plan`);
  await shot(A.page, 'list');

  const firstLabel = (await ticks(A.page).nth(0).getAttribute('aria-label')).split('  ')[0];
  const firstId = await ticks(A.page).nth(0).getAttribute('data-testid');
  await ticks(A.page).nth(0).click();
  await A.page.locator(`[data-testid="${firstId}"][aria-checked="true"]`).waitFor();
  log('A ticked', firstLabel);

  await A.page.getByTestId('shop-add').fill('2 L milk');
  await A.page.getByTestId('shop-add-btn').click();
  await A.page.getByTestId('shop-add').fill('dishwashing liquid');
  await A.page.getByTestId('shop-add-btn').click();
  await A.page.getByText('Dishwashing liquid').waitFor();
  await A.page.getByText('HOUSEHOLD', { exact: false }).first().waitFor();
  log('A added own items; dishwashing liquid went to the Household aisle');

  // store links
  await A.page.getByText(firstLabel, { exact: false }).first().click();
  const wl = A.page.getByText('Find at Woolworths').first();
  await wl.waitFor();
  log('item details show store search links');
  await A.page.getByText(firstLabel, { exact: false }).first().click();

  // ---- household: B joins with A's code and sees the same list
  await A.page.getByTestId('shop-household').click();
  const code = (await A.page.getByTestId('invite-code').innerText()).trim();
  await A.page.getByText('Back to the list').click();
  log('invite code', code);

  const ctxB = await browser.newContext();
  const B = await signUp(ctxB, 'B', 85);
  await B.page.getByTestId('tab-shop').click();
  await B.page.getByTestId('shop-household').click();
  await B.page.getByTestId('join-code').fill(code);
  await B.page.getByTestId('join-btn').click();
  await B.page.getByText('2 people').waitFor();
  await B.page.getByText('Back to the list').click();
  await B.page.getByText('Dishwashing liquid').waitFor();
  if ((await itemState(B.page, firstLabel)) !== 'true') throw new Error("B doesn't see A's tick");
  log("B joined and sees A's list, own items and tick");

  // B ticks something; A sees it within a poll
  const bBox = B.page.locator('[role="checkbox"][aria-checked="false"]').first();
  const bLabel = (await bBox.getAttribute('aria-label')).split('  ')[0];
  await bBox.click();
  await A.page.waitForFunction((l) => [...document.querySelectorAll('[role="checkbox"]')]
    .some((e) => e.getAttribute('aria-label')?.startsWith(l) && e.getAttribute('aria-checked') === 'true'), bLabel, { timeout: 15000 });
  log('A saw B tick', bLabel, 'without refreshing');

  // ---- offline on A: tick, see it queued, come back, B gets it
  await ctxA.setOffline(true);
  const oBox = A.page.locator('[role="checkbox"][aria-checked="false"]').first();
  const oLabel = (await oBox.getAttribute('aria-label')).split('  ')[0];
  await oBox.click();
  await A.page.getByText(/^Offline\./).waitFor();
  await shot(A.page, 'offline');
  log('offline tick shown and queued');
  await ctxA.setOffline(false);
  await B.page.waitForFunction((l) => [...document.querySelectorAll('[role="checkbox"]')]
    .some((e) => e.getAttribute('aria-label')?.startsWith(l) && e.getAttribute('aria-checked') === 'true'), oLabel, { timeout: 20000 });
  log('back online: B received the queued tick', oLabel);

  // ---- text export and share link
  await A.page.getByTestId('shop-send').click();
  await A.page.getByText(/Copied|Shared/).waitFor();
  const text = await A.page.evaluate(() => navigator.clipboard.readText());
  if (!text.includes('Main shop') || !text.includes('Dishwashing liquid')) throw new Error('text export missing lines');
  log('send as text:', text.split('\n').length, 'lines');

  await A.page.getByTestId('shop-link').click();
  await A.page.getByText('Open link / print').waitFor();
  const link = (await A.page.evaluate(() => navigator.clipboard.readText())).match(/https?:\S+/)[0];
  const ctxW = await browser.newContext();
  const W = await ctxW.newPage();
  await W.goto(link);
  await W.getByText('Shopping list, week of', { exact: false }).waitFor();
  const wBox = W.locator('input[type=checkbox]:not(:checked)').first();
  const wId = Number(await wBox.getAttribute('data-id'));
  await W.locator(`#i${wId}`).click();
  await W.locator(`#i${wId}:checked`).waitFor();
  await W.waitForFunction(() => !localStorage.getItem(Object.keys(localStorage).find((k) => k.startsWith('fw-queue')) || 'x') ||
    localStorage.getItem(Object.keys(localStorage).find((k) => k.startsWith('fw-queue'))) === '[]');
  await shot(W, 'share-page');
  await A.page.waitForFunction(() => true);
  const lst = await (await fetch(`${API}/lists/current`, { headers: { 'X-Token': A.token } })).json();
  const ticked = lst.trips.flatMap((t) => t.aisles.flatMap((a) => a.items)).find((i) => i.id === wId);
  if (!ticked?.checked) throw new Error('tick from the share page did not save');
  log('share link opens in a browser without the app, and its ticks save');

  // ---- pantry: "already have it" and a staple
  const before = await ticks(A.page).count();
  const pBox = A.page.locator('[role="checkbox"][aria-checked="false"]').first();
  const pLabel = (await pBox.getAttribute('aria-label')).split('  ')[0];
  const pId = (await pBox.getAttribute('data-testid')).replace('tick-', '');
  await A.page.getByText(pLabel, { exact: false }).first().click();
  await A.page.getByTestId(`have-${pId}`).click();
  await A.page.waitForFunction((n) => document.querySelectorAll('[role="checkbox"]').length < n, before, { timeout: 15000 });
  await A.page.getByText('Using what you have', { exact: false }).waitFor();
  log('"Already have it" took', pLabel, 'off and into the pantry');
  await A.page.getByTestId('shop-pantry').click();
  await A.page.getByText('Pantry').first().waitFor();
  await shot(A.page, 'pantry');
  await A.page.getByText('Back to the list').click();

  // price
  const prBox = A.page.locator('[role="checkbox"]').first();
  const prId = (await prBox.getAttribute('data-testid')).replace('tick-', '');
  const prLabel = (await prBox.getAttribute('aria-label')).split('  ')[0];
  await A.page.getByText(prLabel, { exact: false }).first().click();
  await A.page.getByTestId(`price-${prId}`).fill('4.50');
  await A.page.getByTestId(`price-${prId}`).blur();
  await A.page.getByText(/about \$4\.50/).first().waitFor({ timeout: 15000 });
  log('price entered: list shows an estimate');
  await shot(A.page, 'final');

  console.log('\nE2E PASSED');
} catch (e) {
  console.error('\nE2E FAILED:', e.message);
  process.exitCode = 1;
} finally {
  await browser.close();
}
