import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { readFileSync, writeFileSync, existsSync } from 'node:fs';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { chromium } from 'playwright-core';
import { showDemoCaption } from './demo-recording.mjs';

const frontend = resolve(dirname(fileURLToPath(import.meta.url)), '..');
const root = resolve(frontend, '..');
const python = join(root, process.platform === 'win32' ? '.venv/Scripts/python.exe' : '.venv/bin/python');
const control = join(root, '.agents/skills/verify-fitness-agent/scripts/control.py');
function execute(binary, args, cwd = root) {
  const result = spawnSync(binary, args, { cwd, encoding: 'utf8', timeout: 120000 });
  if (result.status !== 0) throw new Error(`${args.join(' ')} failed\n${result.stderr || result.stdout || result.error}`);
  return result.stdout.trim();
}
function command(action, run, extra = []) {
  return JSON.parse(execute(python, [control, action, ...(run ? ['--run', run] : []), ...extra]));
}
let browser;
let context;
let run;
let page;
let demoVideo;
const recordDemo = process.argv.includes('--record-demo');
const checks = [];
const start = performance.now();
try {
  execute(process.execPath, ['node_modules/typescript/bin/tsc', '--noEmit'], frontend);
  execute(process.execPath, ['node_modules/vite/bin/vite.js', 'build'], frontend);
  const started = command('start');
  run = started.run;
  const fixture = JSON.parse(readFileSync(join(run, 'fixture.json'), 'utf8'));
  fixture.routine = 'Workout';
  const manifest = JSON.parse(readFileSync(join(run, 'instance.json'), 'utf8'));
  const evidence = join(run, 'evidence');
  const response = await fetch(`${manifest.url}/api/health`);
  assert.equal(response.headers.get('x-verification-instance'), manifest.identity);


  browser = await chromium.launch({ channel: 'chrome', headless: true });
  context = await browser.newContext({
    viewport: { width: 430, height: 932 },
    ...(recordDemo ? { recordVideo: { dir: join(evidence, 'video'), size: { width: 430, height: 932 } }, slowMo: 100 } : {}),
  });
  page = await context.newPage();
  if (recordDemo) demoVideo = page.video();
  page.setDefaultTimeout(10000);
  async function capture(name) {
    await page.screenshot({ path: join(evidence, `${name}.png`), fullPage: true });
    writeFileSync(join(evidence, `${name}.txt`), await page.locator('body').innerText());
    if (recordDemo) await showDemoCaption(page, name);
  }
  async function api(path) {
    const response = await fetch(manifest.url + path);
    assert.equal(response.headers.get('x-verification-instance'), manifest.identity);
    assert.equal(response.status, 200);
    return response.json();
  }
  function fixtureAction(action) {
    execute(python, [join(root, 'scripts/e2e_fixture.py'), '--run', run, action]);
  }
  await page.goto(new URL('/app', started.url).toString());
  fixture.date = await page.evaluate(() => {
    const date = new Date();
    return `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, '0')}-${String(date.getDate()).padStart(2, '0')}`;
  });
  writeFileSync(join(run, 'fixture.json'), JSON.stringify(fixture, null, 2));
  const navigation = page.locator('.tl-sidebar nav');
  const navigationBox = await navigation.boundingBox();
  assert.ok(navigationBox);
  const navigationBottom = await navigation.evaluate(element => Number.parseFloat(getComputedStyle(element).bottom));
  const viewportHeight = page.viewportSize().height;
  const bottomGap = viewportHeight - navigationBox.y - navigationBox.height;
  assert.ok(Math.abs(bottomGap - navigationBottom) <= 1,
    `mobile navigation must respect its bottom inset, received gap=${bottomGap} inset=${navigationBottom}`);
  if (recordDemo) await showDemoCaption(page, 'intro');
  assert.equal(await page.locator('link[rel="manifest"]').getAttribute('href'), '/manifest.webmanifest');
  await page.waitForFunction(() => navigator.serviceWorker.controller !== null);
  const cdp = await context.newCDPSession(page);
  const appManifest = await cdp.send('Page.getAppManifest');
  const installability = await cdp.send('Page.getInstallabilityErrors');
  writeFileSync(join(evidence, 'e2e-pwa.json'), JSON.stringify({ manifest: appManifest,
    installability, scope: 'Chrome capability check in an isolated browser context. Chrome reports the expected in-incognito installability limitation; no OS installation or physical iPhone validation.' }, null, 2));
  assert.deepEqual(appManifest.errors, []);
  assert.equal(JSON.parse(appManifest.data).name, 'Stride');
  assert.deepEqual(installability.installabilityErrors.filter(error => error.errorId !== 'in-incognito'), []);
  await cdp.detach();
  checks.push('Chrome parsed the manifest and activated the service worker; installability has only the expected in-incognito limitation');
  await page.getByRole('button', { name: 'History', exact: true }).click();
  await page.getByRole('button', { name: 'Log without a routine', exact: true }).click();
  assert.equal(await page.getByRole('textbox', { name: 'Workout name', exact: true }).count(), 0);
  assert.equal(await page.getByLabel('Date completed', { exact: true }).count(), 0);
  await page.getByRole('textbox', { name: 'Workout notes', exact: true }).fill(fixture.notes);
  await page.getByRole('button', { name: 'Add exercise', exact: true }).click();
  await page.getByRole('button', { name: 'Hammer curl Biceps · Dumbbell', exact: true }).click();
  await page.getByRole('button', { name: 'Add set', exact: true }).click();
  for (const [i, set] of fixture.sets.entries()) {
    const label = `${fixture.exercise} set ${i + 1}`;
    await page.getByLabel(`${label} weight`, { exact: true }).fill(String(set.load_kg));
    await page.getByLabel(`${label} reps`, { exact: true }).fill(String(set.reps));
    await page.getByLabel(`${label} RIR`, { exact: true }).fill(set.rir === null ? '' : String(set.rir));
  }
  command('snapshot', run, ['--name', 'before']);
  await page.reload();
  await page.getByRole('button', { name: 'Resume workout', exact: true }).click();
  for (const [i, set] of fixture.sets.entries()) {
    for (const [field, value] of [['weight', set.load_kg], ['reps', set.reps], ['RIR', set.rir]]) {
      assert.equal(await page.getByLabel(`${fixture.exercise} set ${i + 1} ${field}`, { exact: true }).inputValue(), value === null ? '' : String(value));
    }
  }
  assert.equal((await api('/api/state')).sessions.length, 0);
  checks.push('draft recovered without creating session');
  await capture('e2e-before-send');
  await page.getByRole('button', { name: 'Finish', exact: true }).click();
  await page.getByText('Workout saved. Analysis queued.', { exact: true }).waitFor();
  await page.reload();
  await page.getByRole('button', { name: 'History', exact: true }).click();
  await page.getByRole('button', { name: `View or edit ${fixture.routine}, ${fixture.date}`, exact: true }).click();
  const details = (await page.locator('body').innerText()).replace(/\s+/g, ' ');
  for (const fact of ['6.5 kg × 10 reps RIR 0', '7 kg × 8 reps RIR —', fixture.notes]) assert.ok(details.includes(fact), fact);
  await capture('e2e-after-reload');
  command('verify', run);
  command('snapshot', run, ['--name', 'after-reload']);
  checks.push('active workout Finish saved exact SQLite/API values and survived reload');
  await page.getByRole('button', { name: 'Close dialog', exact: true }).click();
  fixtureAction('outage');
  const recoveryNotice = page.locator('.agent-review-recovery').filter({ hasText: fixture.routine });
  await recoveryNotice.getByRole('status').waitFor();
  assert.match(await recoveryNotice.getByRole('status').innerText(), /Waiting for Ollama|Retry in/);
  await capture('e2e-waiting');
  const waiting = (await api('/api/analyses')).analyses[0];
  assert.equal(waiting.status, 'queued');
  assert.ok(waiting.recovery?.next_attempt_at);
  fixtureAction('recover');
  const recovered = (await api('/api/analyses')).analyses[0];
  assert.equal(recovered.id, waiting.id);
  assert.equal(recovered.status, 'completed');
  assert.equal(recovered.review.status, 'completed');
  assert.equal((await api('/api/state')).sessions.length, 1);
  await recoveryNotice.waitFor({ state: 'detached' });
  await capture('e2e-recovered');
  checks.push('simulated model outage, retry and recovery without duplicate workout');
  fixtureAction('recording');
  await page.reload();
  await page.getByRole('button', { name: 'Workout', exact: true }).click();
  const recordingCard = page.locator('.tl-routine').filter({ has: page.getByRole('heading', { name: 'Recording fixture', exact: true }) });
  await recordingCard.locator('summary[aria-label="Options for Recording fixture"]').click();
  await recordingCard.getByRole('button', { name: 'Edit routine', exact: true }).click();
  const curl = page.locator('.tl-exercise').filter({ has: page.getByRole('heading', { name: /Recording curl/ }) });
  await curl.locator('.tl-superset-control summary').click();
  await page.getByLabel('Combine Recording curl with', { exact: true }).selectOption({ label: 'Recording press' });
  await page.getByText('Superset with Recording press', { exact: true }).waitFor();
  await page.getByRole('button', { name: 'Save changes', exact: true }).click();
  const pairedRoutine = (await api('/api/state')).routines.find(item => item.name === 'Recording fixture');
  assert.ok(pairedRoutine.exercises[0].superset_group, JSON.stringify(pairedRoutine.exercises));
  assert.equal(pairedRoutine.exercises[0].superset_group, pairedRoutine.exercises[1].superset_group);
  checks.push('routine editor combines exercises into one saved superset');
  fixtureAction('proposal');
  await page.reload();
  await page.getByRole('button', { name: 'History', exact: true }).click();
  const reviewCard = page.locator('.agent-proposal').filter({ hasText: 'E2E approval fixture' });
  await reviewCard.locator('.agent-proposal-review > summary').click();
  const beforeApproval = await api('/api/state');
  const pending = (await api('/api/proposals')).proposals.find(item => item.status === 'pending');
  assert.ok(pending);
  const basis = pending.payload.justification;
  assert.equal(basis.goal.text, 'Synthetic E2E approval fixture');
  assert.equal(basis.approval_required, true);
  assert.ok(basis.records.length && basis.calculations.length && basis.uncertainties.length);
  const decisionBasis = reviewCard.locator('details[aria-label="Decision basis"]');
  await decisionBasis.locator('summary').first().click();
  await decisionBasis.getByText(basis.goal.text, { exact: true }).waitFor();
  await decisionBasis.getByText(basis.calculations[0].text, { exact: true }).waitFor();
  await decisionBasis.locator('details > summary').click();
  await decisionBasis.getByText('S1: 6.5 kg × 10 reps · RIR 1', { exact: true }).waitFor();
  const plannedBeforeApproval = beforeApproval.routines.find(routine => routine.id === 'e2e-approval-routine');
  assert.equal(plannedBeforeApproval.exercises[0].targetRirMin, 1);
  assert.equal(plannedBeforeApproval.exercises[0].targetRirMax, 2);
  assert.equal(plannedBeforeApproval.exercises[0].nextTargets, undefined);
  await reviewCard.getByRole('status').filter({ hasText: 'Pending approval. Not applied.' }).waitFor();
  checks.push('proposal shows confirmed goal, calculated basis and exact supporting sets before approval');
  await capture('e2e-pending-proposal');
  const approve = reviewCard.getByRole('button', { name: 'Approve', exact: true });
  await Promise.all([
    page.waitForResponse(response => response.url().endsWith('/api/proposals/decision')
      && response.request().method() === 'POST' && response.status() === 200),
    approve.click(),
  ]);
  await reviewCard.waitFor({ state: 'detached' });
  const approved = (await api('/api/proposals')).proposals.find(item => item.status === 'approved');
  assert.ok(approved);
  const reviewedRoutine = approved.payload.after.routines.find(item => item.id === 'e2e-approval-routine');
  const reviewedExercise = reviewedRoutine.exercises.find(item => item.exerciseId === 'custom-e2e');
  assert.deepEqual([reviewedExercise.targetRirMin, reviewedExercise.targetRirMax], [2, 3]);
  const savedExercise = (await api('/api/state')).routines.find(item => item.id === 'e2e-approval-routine').exercises[0];
  assert.deepEqual([savedExercise.targetRirMin, savedExercise.targetRirMax], [2, 3]);
  assert.deepEqual((await api('/api/state')).sessions, beforeApproval.sessions);
  writeFileSync(join(evidence, 'e2e-approval-api.json'), JSON.stringify({ proposal_id: approved.id,
    status: approved.status, targets: [savedExercise.targetRirMin, savedExercise.targetRirMax],
    executed_sessions_unchanged: true }, null, 2));
  await page.reload();
  await page.getByRole('button', { name: 'History', exact: true }).click();
  assert.equal(await page.getByRole('button', { name: 'Approve', exact: true }).count(), 0);
  assert.equal((await api('/api/proposals')).proposals.find(item => item.id === approved.id).status, 'approved');
  await capture('e2e-approved');
  fixtureAction('verify-approval');
  checks.push('approval persists only future targets, preserves performed sets and survives reload');
  await page.getByRole('button', { name: 'Workout', exact: true }).click();
  await recordingCard.getByRole('button', { name: 'Start workout', exact: true }).click();
  for (const name of ['Recording curl', 'Recording press']) {
    for (let index = 1; index <= 3; index++) {
      await page.getByLabel(`${name} set ${index} weight`, { exact: true }).fill(index === 1 ? '10' : '20');
      await page.getByLabel(`${name} set ${index} reps`, { exact: true }).fill('10');

    }
  }
  const curlPreparation = page.locator('.tl-preparation').filter({ has: page.getByLabel('Warm-up for Recording curl', { exact: true }) });
  await curlPreparation.locator('summary').filter({ hasText: 'Warm-up' }).click();
  await page.getByLabel('Warm-up for Recording curl', { exact: true }).selectOption('yes');
  await curlPreparation.locator('summary').filter({ hasText: 'Preparation' }).click();
  await page.getByLabel('Preparation sets for Recording curl', { exact: true }).selectOption('no');
  const pressPreparation = page.locator('.tl-preparation').filter({ has: page.getByLabel('Preparation sets for Recording press', { exact: true }) });
  await pressPreparation.locator('summary').filter({ hasText: 'Preparation' }).click();
  await page.getByLabel('Preparation sets for Recording press', { exact: true }).selectOption('yes');
  await page.getByRole('button', { name: '+ Add cardio', exact: true }).click();
  await page.getByLabel('Cardio 1 activity', { exact: true }).fill('Walking');
  await page.getByLabel('Cardio 1 Duration (min)', { exact: true }).fill('13');
  await page.getByLabel('Cardio 1 Speed (km/h)', { exact: true }).fill('4,5');
  await page.getByLabel('Cardio 1 Incline (%)', { exact: true }).fill('13');
  await page.reload();
  await page.getByRole('button', { name: 'Resume workout', exact: true }).click();
  assert.equal(await page.getByLabel('Cardio 1 Speed (km/h)', { exact: true }).inputValue(), '4,5');
  await page.getByText('Superset with Recording press', { exact: true }).waitFor();
  assert.equal(await page.getByLabel('Warm-up for Recording curl', { exact: true }).inputValue(), 'yes');
  assert.equal(await page.getByLabel('Preparation sets for Recording curl', { exact: true }).inputValue(), 'no');
  assert.equal(await page.getByLabel('Warm-up for Recording press', { exact: true }).inputValue(), '');
  assert.equal(await page.getByLabel('Preparation sets for Recording press', { exact: true }).inputValue(), 'yes');
  await capture('e2e-recording-draft');
  await context.setOffline(true);
  await page.getByRole('button', { name: 'Finish', exact: true }).click();
  await page.getByRole('region', { name: 'Workouts waiting to sync', exact: true }).waitFor();
  assert.equal((await api('/api/state')).sessions.filter(s => s.routine === 'Recording fixture').length, 0);
  await context.setOffline(false);
  await page.getByText('Workout saved. Analysis queued.', { exact: true }).waitFor({ timeout: 20000 });
  await page.reload();
  await page.getByRole('button', { name: 'History', exact: true }).click();
  const recorded = (await api('/api/state')).sessions.find(s => s.routine === 'Recording fixture');
  assert.ok(recorded);
  await page.getByRole('button', { name: `View or edit Recording fixture, ${recorded.date}`, exact: true }).click();
  await page.getByRole('region', { name: 'Recorded cardio', exact: true }).waitFor();
  assert.match(await page.locator('.tl-details').innerText(), /4.5 km\/h/);
  await capture('e2e-recording-reloaded');
  fixtureAction('verify-recording');
  checks.push('active workout sets, supersets, preparation state and cardio survive draft reload and offline sync exactly once in SQLite');
  if (recordDemo) await showDemoCaption(page, 'outro');
  writeFileSync(join(evidence, 'e2e-result.json'), JSON.stringify({ passed: true, checks, elapsed_ms: performance.now() - start,
    scope: 'Headless installed Chrome, synthetic records, disposable SQLite, simulated model. Not physical iPhone or real Ollama.' }, null, 2));
  console.log(JSON.stringify({ passed: true, checks, run, evidence }, null, 2));
} catch (error) {
  if (run) {
    if (page && !page.isClosed()) await page.screenshot({ path: join(run, 'evidence/e2e-failed.png') }).catch(() => {});
    writeFileSync(join(run, 'evidence/e2e-result.json'), JSON.stringify({ passed: false, checks, error: String(error) }, null, 2));
  }
  console.error(error);
  process.exitCode = 1;
} finally {
  try { await context?.close(); }
  catch (error) { console.error('Browser context cleanup failed.', error); process.exitCode = 1; }
  try { await browser?.close(); }
  catch (error) { console.error('Browser cleanup failed.', error); process.exitCode = 1; }
  if (demoVideo && run && !process.exitCode) {
    const target = join(run, 'evidence/stride-portfolio-demo.webm');
    await demoVideo.saveAs(target);
    console.log(JSON.stringify({ video: target, scope: 'Synthetic data and controlled model, recorded in desktop Chrome at a mobile viewport.' }));
  }
  if (run) {
    try {
      const cleanup = command('stop', run);
      assert.ok(cleanup.stopped && cleanup.scratch_removed && cleanup.evidence_preserved);
      assert.ok(existsSync(join(run, 'evidence/e2e-result.json')));
      console.log(JSON.stringify({ cleanup, run }));
    } catch (error) { console.error('Cleanup failed. Preserve run for investigation.', error); process.exitCode = 1; }
  }
}
