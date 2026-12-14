



import {
  animate,
  motion,
  type MotionValue,
  useMotionValue,
  useMotionValueEvent,
  useReducedMotion,
  useTransform,
} from 'framer-motion';
import {
  type KeyboardEvent,
  type PointerEvent,
  useEffect,
  useRef,
  useState,
} from 'react';
import { formatRestTime, REST_DURATION_OPTIONS } from '../../lib/training/rest-timer';

const ITEM_HEIGHT = 36;
const ITEM_ANGLE = 20;
const RADIUS = Math.round((ITEM_HEIGHT / 2 / Math.tan((ITEM_ANGLE / 2) * (Math.PI / 180))) * 100) / 100;
const WINDOW = Math.ceil(90 / ITEM_ANGLE);
const VIEW_HEIGHT = Math.round(RADIUS * 2) + ITEM_HEIGHT / 2;
const MAX_OVERSCROLL = 1.2;
const VELOCITY_WINDOW_MS = 80;
const TAP_SLOP = 4;
const COAST = 0.32;

const damp = (distance: number, max: number) => max * (1 - Math.exp(-distance / max));

function hapticTick() {
  if ('vibrate' in navigator) navigator.vibrate(1);
}

export function RestWheelPicker({ value, onValueChange }: {
  value: number;
  onValueChange: (seconds: number) => void;
}) {
  const selectedIndex = Math.max(REST_DURATION_OPTIONS.indexOf(value as typeof REST_DURATION_OPTIONS[number]), 0);
  const reduceMotion = useReducedMotion();
  const position = useMotionValue(selectedIndex);
  const [center, setCenter] = useState(selectedIndex);
  const animation = useRef<ReturnType<typeof animate> | null>(null);
  const pointerType = useRef('mouse');
  const drag = useRef<{
    id: number;
    startY: number;
    startPosition: number;
    moved: boolean;
    samples: { t: number; v: number }[];
  } | null>(null);
  const wheel = useRef<HTMLDivElement>(null);
  const drum = useTransform(position, p => `translateZ(${-RADIUS}px) rotateX(${p * ITEM_ANGLE}deg)`);

  useMotionValueEvent(position, 'change', p => {
    const rounded = Math.round(p);
    if (rounded === center) return;
    setCenter(rounded);
    if (pointerType.current === 'touch') hapticTick();
  });

  useEffect(() => {
    if (drag.current || animation.current || Math.round(position.get()) === selectedIndex) return;
    position.jump(selectedIndex);
  }, [position, selectedIndex]);

  useEffect(() => () => animation.current?.stop(), []);

  const settle = () => {
    animation.current = null;
    const seconds = REST_DURATION_OPTIONS[Math.round(position.get())];
    if (seconds !== undefined) onValueChange(seconds);
  };

  const clampIndex = (index: number) => Math.min(Math.max(index, 0), REST_DURATION_OPTIONS.length - 1);

  const goTo = (target: number) => {
    animation.current?.stop();
    animation.current = null;
    if (reduceMotion) {
      position.jump(target);
      settle();
      return;
    }
    animation.current = animate(position, target, {
      type: 'spring',
      duration: 0.4,
      bounce: 0.15,
      restDelta: 0.001,
      onComplete: settle,
    });
  };

  const withOverscroll = (raw: number) => {
    if (raw < 0) return -damp(-raw, MAX_OVERSCROLL);
    const last = REST_DURATION_OPTIONS.length - 1;
    if (raw > last) return last + damp(raw - last, MAX_OVERSCROLL);
    return raw;
  };

  const handlePointerDown = (event: PointerEvent<HTMLDivElement>) => {
    if (drag.current || (event.pointerType === 'mouse' && event.button !== 0)) return;
    animation.current?.stop();
    animation.current = null;
    pointerType.current = event.pointerType;
    event.currentTarget.setPointerCapture(event.pointerId);
    drag.current = {
      id: event.pointerId,
      startY: event.clientY,
      startPosition: position.get(),
      moved: false,
      samples: [{ t: event.timeStamp, v: position.get() }],
    };
  };

  const handlePointerMove = (event: PointerEvent<HTMLDivElement>) => {
    const current = drag.current;
    if (!current || current.id !== event.pointerId) return;
    const dy = event.clientY - current.startY;
    if (!current.moved && Math.abs(dy) < TAP_SLOP) return;
    current.moved = true;
    const raw = current.startPosition - dy / ITEM_HEIGHT;
    position.set(withOverscroll(raw));
    current.samples.push({ t: event.timeStamp, v: raw });
    while (current.samples.length > 2 && event.timeStamp - current.samples[0].t > VELOCITY_WINDOW_MS) {
      current.samples.shift();
    }
  };

  const handlePointerUp = (event: PointerEvent<HTMLDivElement>) => {
    const current = drag.current;
    if (!current || current.id !== event.pointerId) return;
    drag.current = null;

    if (!current.moved) {
      const rect = event.currentTarget.getBoundingClientRect();
      const offsetY = event.clientY - (rect.top + rect.height / 2);
      const ratio = Math.max(-1, Math.min(1, offsetY / RADIUS));
      const rows = Math.round((Math.asin(ratio) * 180) / Math.PI / ITEM_ANGLE);
      goTo(clampIndex(Math.round(position.get()) + rows));
      return;
    }

    const first = current.samples[0];
    const last = current.samples.at(-1) ?? first;
    const elapsed = (last.t - first.t) / 1000;
    const paused = event.timeStamp - last.t > VELOCITY_WINDOW_MS;
    const velocity = elapsed > 0 && !paused ? (last.v - first.v) / elapsed : 0;
    const currentPosition = position.get();
    const outOfBounds = currentPosition < 0 || currentPosition > REST_DURATION_OPTIONS.length - 1;
    if (reduceMotion || outOfBounds || Math.abs(velocity) < 2) {
      goTo(clampIndex(Math.round(currentPosition)));
      return;
    }
    const target = clampIndex(Math.round(currentPosition + velocity * COAST));
    animation.current = animate(position, target, {
      type: 'spring',
      velocity,
      stiffness: 140,
      damping: 24,
      restDelta: 0.005,
      onComplete: settle,
    });
  };

  const handleKeyDown = (event: KeyboardEvent<HTMLDivElement>) => {
    const moves: Record<string, number> = { ArrowUp: 1, ArrowDown: -1, PageUp: 5, PageDown: -5 };
    const index = Math.round(position.get());
    let target: number;
    if (event.key === 'Home') target = 0;
    else if (event.key === 'End') target = REST_DURATION_OPTIONS.length - 1;
    else if (event.key in moves) target = clampIndex(index + moves[event.key]);
    else return;
    event.preventDefault();
    animation.current?.stop();
    pointerType.current = 'keyboard';
    position.jump(target);
    settle();
  };

  useEffect(() => {
    const node = wheel.current;
    if (!node) return;
    let timer: number | undefined;
    const onWheel = (event: WheelEvent) => {
      event.preventDefault();
      animation.current?.stop();
      animation.current = null;
      pointerType.current = 'mouse';
      const raw = position.get() + (event.deltaY / ITEM_HEIGHT) * 0.4;
      position.set(Math.min(Math.max(raw, -0.4), REST_DURATION_OPTIONS.length - 0.6));
      window.clearTimeout(timer);
      timer = window.setTimeout(() => goTo(clampIndex(Math.round(position.get()))), 120);
    };
    node.addEventListener('wheel', onWheel, { passive: false });
    return () => {
      node.removeEventListener('wheel', onWheel);
      window.clearTimeout(timer);
    };
  }, [position]);

  const rows: number[] = [];
  for (let index = center - WINDOW; index <= center + WINDOW; index++) {
    if (index >= 0 && index < REST_DURATION_OPTIONS.length) rows.push(index);
  }

  return <div
    aria-label="Rest duration"
    aria-valuemax={REST_DURATION_OPTIONS.length - 1}
    aria-valuemin={0}
    aria-valuenow={selectedIndex}
    aria-valuetext={formatRestTime(REST_DURATION_OPTIONS[selectedIndex])}
    className="tl-rest-wheel"
    onKeyDown={handleKeyDown}
    onLostPointerCapture={handlePointerUp}
    onPointerCancel={handlePointerUp}
    onPointerDown={handlePointerDown}
    onPointerMove={handlePointerMove}
    onPointerUp={handlePointerUp}
    ref={wheel}
    role="spinbutton"
    style={{ height: VIEW_HEIGHT }}
    tabIndex={0}
  >
    <div className="tl-rest-wheel-selection" aria-hidden="true" />
    <span className="tl-rest-wheel-tick is-start" aria-hidden="true" />
    <span className="tl-rest-wheel-tick is-end" aria-hidden="true" />
    <div className="tl-rest-wheel-mask">
      <WheelDrum drum={drum} rows={rows} />
      <WheelDrum selected drum={drum} rows={rows} />
    </div>
  </div>;
}

function WheelDrum({ drum, rows, selected = false }: {
  drum: MotionValue<string>;
  rows: number[];
  selected?: boolean;
}) {
  return <div className={`tl-rest-wheel-layer${selected ? ' is-selected' : ''}`} aria-hidden="true">
    <motion.div className="tl-rest-wheel-drum" style={{ transform: drum, transformStyle: 'preserve-3d' }}>
      {rows.map(index => <div className="tl-rest-wheel-row" key={index} style={{
        height: ITEM_HEIGHT,
        top: -ITEM_HEIGHT / 2,
        transform: `rotateX(${-index * ITEM_ANGLE}deg) translateZ(${RADIUS}px)`,
      }}>{formatRestTime(REST_DURATION_OPTIONS[index])}</div>)}
    </motion.div>
  </div>;
}
