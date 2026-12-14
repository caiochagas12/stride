import { createRoot } from 'react-dom/client';
import './base.css';
import WorkoutTracker from './components/WorkoutTracker';
import { LayoutDiagnostics } from './components/LayoutDiagnostics';
import { StrideLanding } from './components/StrideLanding';

if (import.meta.env.PROD && 'serviceWorker' in navigator) {
  void navigator.serviceWorker.register('/sw.js', { updateViaCache: 'none' }).catch(() => {
    console.warn('Offline page preparation unavailable. Keep the app open if connection is lost.');
  });
}

const appPath = window.location.pathname === '/app' || window.location.pathname === '/app/';

createRoot(document.getElementById('root')!).render(appPath ? <>
  <WorkoutTracker />
  {new URLSearchParams(window.location.search).get('layout-debug') === '1' && <LayoutDiagnostics />}
</> : <StrideLanding />);
