// Executar dentro de cua_repl, usando uma aba da instância retornada por control.py.
import { readFile, writeFile } from 'node:fs/promises';
import { join } from 'node:path';

async function capture(tab, run, name) {
  const tree = await tab.getAXState({ emit: false, disableDiffing: true });
  await writeFile(join(run, 'evidence', `${name}.txt`), tree);
  await writeFile(join(run, 'evidence', `${name}.png`), await tab.getScreenshot({ emit: false }));
  return tree;
}

async function checkInstance(tab, run) {
  const instance = JSON.parse(await readFile(join(run, 'instance.json'), 'utf8'));
  const tree = await tab.getAXState({ emit: false, disableDiffing: true });
  if (!tree.includes(`127.0.0.1:${instance.port}/`)) {
    throw new Error('A aba não está na instância descartável. Execute doctor e vincule a URL correta.');
  }
}

export async function fillWorkout(tab, run) {
  await checkInstance(tab, run);
  const fixture = JSON.parse(await readFile(join(run, 'fixture.json'), 'utf8'));
  await tab.playwright.getByRole('button', { name: 'Workout log', exact: true }).click();
  await tab.getAXState({ emit: false });
  await tab.playwright.getByRole('button', { name: 'Log without a routine', exact: true }).click();
  await tab.getAXState({ emit: false });
  await tab.playwright.getByRole('textbox', { name: 'Workout name', exact: true }).fill(fixture.routine);
  await tab.playwright.getByLabel('Date completed', { exact: true }).fill(fixture.date);
  await tab.playwright.getByRole('textbox', { name: 'Workout notes', exact: true }).fill(fixture.notes);
  await tab.playwright.getByRole('button', { name: 'Add exercise', exact: true }).click();
  await tab.getAXState({ emit: false });
  await tab.playwright.getByRole('button', { name: 'Hammer curl Biceps · Weight per dumbbell', exact: true }).click();
  await tab.getAXState({ emit: false });
  await tab.playwright.getByRole('button', { name: 'Add another set', exact: true }).click();
  await tab.getAXState({ emit: false });
  for (let i = 0; i < fixture.sets.length; i++) {
    const set = fixture.sets[i];
    const label = `${fixture.exercise} set ${i + 1}`;
    await tab.playwright.getByLabel(`${label} weight`, { exact: true }).fill(String(set.load_kg));
    await tab.playwright.getByLabel(`${label} reps`, { exact: true }).fill(String(set.reps));
    await tab.playwright.getByLabel(`${label} RIR`, { exact: true }).fill(set.rir === null ? '' : String(set.rir));
  }
  return capture(tab, run, 'before-send');
}

export async function submitWorkout(tab, run) {
  await checkInstance(tab, run);
  await tab.playwright.getByRole('button', { name: 'Send', exact: true }).click();
  const notice = tab.playwright.getByText('Workout saved. Analysis queued.', { exact: true });
  await notice.waitFor({ state: 'visible', timeoutMs: 10000 });
  return capture(tab, run, 'after-send');
}

export async function recoverBeforeSending(tab, run) {
  await checkInstance(tab, run);
  const fixture = JSON.parse(await readFile(join(run, 'fixture.json'), 'utf8'));
  await tab.reload();
  await tab.getAXState({ emit: false });
  const resume = tab.playwright.getByRole('button', { name: 'Resume workout', exact: true });
  await resume.waitFor({ state: 'visible', timeoutMs: 10000 });
  await capture(tab, run, 'draft-recovery');
  await resume.click();
  const tree = await capture(tab, run, 'draft-resumed');
  for (let i = 0; i < fixture.sets.length; i++) {
    const set = fixture.sets[i];
    for (const [field, value] of [['weight', set.load_kg], ['reps', set.reps], ['RIR', set.rir]]) {
      const label = `${fixture.exercise} set ${i + 1} ${field}`;
      const line = tree.split('\n').find(line => line.includes(label));
      if (!line || (value === null ? line.includes('Value:') : !line.includes(`Value: ${value}`))) {
        throw new Error(`Rascunho recuperado diverge em ${label}`);
      }
    }
  }
  return { passed: true, tree };
}

export async function reloadAndInspect(tab, run) {
  await checkInstance(tab, run);
  const fixture = JSON.parse(await readFile(join(run, 'fixture.json'), 'utf8'));
  await tab.reload();
  await tab.getAXState({ emit: false });
  await tab.playwright.getByRole('button', { name: 'Workout log', exact: true }).click();
  await tab.getAXState({ emit: false });
  await tab.playwright.getByRole('button', { name: `View or edit ${fixture.routine}, ${fixture.date}`, exact: true }).click();
  const tree = await capture(tab, run, 'after-reload');
  const visible = tree.replace(/\s+/g, ' ');
  for (const fact of ['Hammer curl', '6.5 kg × 10 reps RIR 0', '7 kg × 8 reps RIR —', fixture.notes]) {
    if (!visible.includes(fact)) throw new Error(`Dado ausente na interface após reload: ${fact}`);
  }
  return { passed: true, checks: ['exercise', 'first_set_rir_zero', 'second_set_rir_unknown', 'notes'], tree };
}

export async function measureStep(tab, run, name, action) {
  if (!/^[a-z0-9-]+$/.test(name)) throw new Error('Use um nome simples para a etapa.');
  await checkInstance(tab, run);
  const start = performance.now();
  try {
    const value = await action();
    const result = { name, passed: true, elapsed_ms: performance.now() - start,
      scope: 'CUA action to asserted UI result, including automation overhead. Not pure render time.' };
    await writeFile(join(run, 'evidence', `timing-${name}.json`), JSON.stringify(result, null, 2));
    return value;
  } catch (error) {
    const result = { name, passed: false, elapsed_ms: performance.now() - start,
      error: String(error), scope: 'Failed UI step. Not a successful latency sample.' };
    await writeFile(join(run, 'evidence', `timing-${name}.json`), JSON.stringify(result, null, 2));
    throw error;
  }
}
