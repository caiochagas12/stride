import { useEffect, useEffectEvent, useRef, useState } from 'react';
import { motion, useReducedMotion } from 'framer-motion';
import { Timer, X } from 'lucide-react';
import type { RestTimerState } from '../../lib/training/types';
import { formatRestTime, remainingRestSeconds } from '../../lib/training/rest-timer';
import { Button } from './Button';

export function playRestChime(audio: AudioContext | null) {
  if (audio?.state !== 'running') return;
  const tone = audio.createOscillator();
  const gain = audio.createGain();
  const start = audio.currentTime;
  tone.frequency.value = 740;
  gain.gain.setValueAtTime(0.15, start);
  gain.gain.exponentialRampToValueAtTime(0.001, start + 0.35);
  tone.connect(gain).connect(audio.destination);
  tone.start(start);
  tone.stop(start + 0.35);
}

export function RestTimer({ timer, audio, onDismiss }: {
  timer: RestTimerState; audio: AudioContext | null; onDismiss: () => void;
}) {
  const [now, setNow] = useState(() => Date.now());
  const reduceMotion = useReducedMotion();
  const shouldChime = useRef(now < timer.endsAt);
  const expire = useEffectEvent(() => {
    if (shouldChime.current) {
      shouldChime.current = false;
      playRestChime(audio);
    }
    onDismiss();
  });
  useEffect(() => {
    let timeout: number | undefined;
    const refresh = () => {
      window.clearTimeout(timeout);
      const current = Date.now();
      setNow(current);
      if (current >= timer.endsAt) expire();
      else timeout = window.setTimeout(refresh, Math.min(1000, timer.endsAt - current));
    };
    refresh();
    document.addEventListener('visibilitychange', refresh);
    window.addEventListener('pageshow', refresh);
    return () => {
      window.clearTimeout(timeout);
      document.removeEventListener('visibilitychange', refresh);
      window.removeEventListener('pageshow', refresh);
    };
  }, [timer.endsAt]);
  const remaining = remainingRestSeconds(timer, now);
  if (!remaining) return null;
  return <motion.section className="tl-rest-timer" aria-label={`Rest timer for ${timer.exerciseName}`}
    initial={reduceMotion ? false : { width: 126, height: 48, borderRadius: 24 }}
    animate={{ width: 'auto', height: 64, borderRadius: 'var(--card-radius)' }}
    transition={{
      width: { type: 'spring', stiffness: 380, damping: 24 },
      height: { type: 'spring', stiffness: 300, damping: 22 },
      borderRadius: { type: 'spring', stiffness: 300, damping: 22 },
    }}>
    <Timer size={18} aria-hidden="true" />
    <strong role="timer" aria-live="off">{formatRestTime(remaining)}</strong>
    <motion.div className="tl-rest-timer-details"
      initial={reduceMotion ? false : { opacity: 0 }}
      animate={{ opacity: 1 }}
      transition={{ duration: 0.2, delay: reduceMotion ? 0 : 0.12 }}>
      <progress aria-label="Rest remaining" max={timer.durationSeconds} value={remaining} />
      <Button type="button" className="tl-button" aria-label="Skip rest" onClick={onDismiss}><X size={18} /></Button>
    </motion.div>
  </motion.section>;
}
