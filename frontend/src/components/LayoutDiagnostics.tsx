import { useState } from 'react';

function readLayout() {
  const elements = ['html', 'body', '#root', '.training', '.tl-sidebar', '.tl-main', '.tl-content', '.progress-dashboard', '.progress-stream'];
  const round = (value: number) => Math.round(value * 10) / 10;
  return JSON.stringify({
    viewport: { inner: window.innerWidth, client: document.documentElement.clientWidth,
      scroll: document.documentElement.scrollWidth, screen: screen.width,
      visual: window.visualViewport?.width, scale: window.visualViewport?.scale,
      offset: window.visualViewport?.offsetLeft, pixelRatio: devicePixelRatio },
    elements: elements.map(selector => {
      const element = document.querySelector(selector);
      if (!element) return { selector, missing: true };
      const box = element.getBoundingClientRect(), style = getComputedStyle(element);
      return { selector, width: round(box.width), left: round(box.left), right: round(box.right),
        cssWidth: style.width, maxWidth: style.maxWidth, display: style.display,
        marginLeft: style.marginLeft, marginRight: style.marginRight,
        transform: style.transform, zoom: style.getPropertyValue('zoom') };
    }),
    overflowNodes: Array.from(document.querySelectorAll('body *'))
      .filter(element => !element.closest('[data-layout-debug]') && element.getClientRects().length > 0
        && element.getBoundingClientRect().right > document.documentElement.clientWidth + 1)
      .map(element => {
        const box = element.getBoundingClientRect(), style = getComputedStyle(element);
        return { tag: element.tagName, classes: element.getAttribute('class'),
          width: round(box.width), right: round(box.right), cssWidth: style.width,
          minWidth: style.minWidth, maxWidth: style.maxWidth, position: style.position,
          overflow: style.overflowX, parent: element.parentElement?.getAttribute('class') };
      }).sort((a, b) => b.right - a.right).slice(0, 25),
    overflowingContainers: Array.from(document.querySelectorAll('body *'))
      .filter(element => !element.closest('[data-layout-debug]') && element.getClientRects().length > 0
        && element.scrollWidth > element.clientWidth + 1)
      .map(element => ({ tag: element.tagName, classes: element.getAttribute('class'),
        client: element.clientWidth, scroll: element.scrollWidth, overflow: getComputedStyle(element).overflowX }))
      .slice(0, 25),
    styles: Array.from(document.styleSheets, sheet => sheet.href?.split('/').at(-1)).filter(Boolean),
  }, null, 2);
}

export function LayoutDiagnostics() {
  const [report, setReport] = useState('');
  const [status, setStatus] = useState('');
  async function copy() {
    const current = readLayout();
    setReport(current);
    try { await navigator.clipboard.writeText(current); setStatus('Copied. Paste it in the chat.'); }
    catch { setStatus('Select and copy the details below.'); }
  }
  return <details data-layout-debug style={{ position: 'fixed', right: 12, bottom: 90, zIndex: 10000,
    width: 260, maxWidth: 'calc(100vw - 24px)', border: '1px solid var(--border)',
    borderRadius: 12, padding: 12, background: 'var(--panel)', color: 'var(--ink)' }}>
    <summary style={{ minHeight: 32, cursor: 'pointer' }}>Layout details</summary>
    <button type="button" onClick={() => void copy()} style={{ minHeight: 44, marginTop: 8 }}>Copy layout details</button>
    {status && <p role="status">{status}</p>}
    {report && <textarea aria-label="Layout report" readOnly value={report} style={{ width: '100%', height: 140, fontSize: 16 }}/>}
  </details>;
}
