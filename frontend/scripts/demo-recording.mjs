const captions = {
  intro: 'Stride: a local workout agent. Record sets on mobile, keep the facts in SQLite, and approve changes before they affect your plan.',
  'e2e-before-send': 'A local draft survives a reload before it is sent. RIR zero is a recorded value. An empty RIR means unknown.',
  'e2e-after-reload': 'The same recorded sets are visible after reload. This run checks exact values independently through the API and SQLite.',
  'e2e-waiting': 'The test simulates an unavailable Ollama service. The analysis waits for a retry. Saving the workout did not depend on the model.',
  'e2e-recovered': 'The same analysis recovers over live events. Python rejects an invalid model response and checks the correction. No workout is duplicated.',
  'e2e-pending-proposal': 'A proposal links the confirmed goal, supporting sets, Python calculations and uncertainty. It cannot change the routine until approval.',
  'e2e-approved': 'Approval changes future targets. Previously completed sets stay unchanged. The test checks both facts again after reload.',
  'e2e-recording-draft': 'Warm-up and preparation signals, supersets and structured cardio remain in the local draft. No missing value is invented.',
  'e2e-recording-reloaded': 'The workout was queued offline, synchronized once and reloaded. SQLite checks confirm the preparation signals, sets and cardio.',
  outro: 'React + TypeScript. FastAPI + SQLite. Controlled recovery, explicit approval and reproducible tests. This is Chrome emulation, not a physical iPhone or a real-model evaluation.',
};

export async function showDemoCaption(page, chapter) {
  const caption = captions[chapter];
  if (!caption) throw Error(`Unknown demo chapter: ${chapter}`);
  await page.evaluate(text => {
    const panel = document.createElement('aside');
    panel.id = 'portfolio-demo-caption';
    panel.textContent = `CONTROLLED DEMO · SYNTHETIC DATA\n\n${text}`;
    Object.assign(panel.style, {
      position: 'fixed', left: '12px', right: '12px', bottom: '86px', zIndex: '100000',
      background: '#0a1512f5', color: '#f5f5f5', border: '1px solid #10b981', borderRadius: '16px',
      padding: '18px', font: '16px/1.5 system-ui,sans-serif', whiteSpace: 'pre-line', pointerEvents: 'none',
    });
    (document.querySelector('dialog[open]') ?? document.body).append(panel);
  }, caption);
  await page.waitForTimeout(12000);
  await page.locator('#portfolio-demo-caption').evaluate(element => element.remove());
}
