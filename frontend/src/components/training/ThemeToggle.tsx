import { motion, useReducedMotion } from 'framer-motion';
import { Moon, Sun } from 'lucide-react';
import type { Theme } from '../../lib/training/types';

interface ThemeToggleProps {
  theme: Theme;
  onToggle: () => void;
}


export function ThemeToggle({ theme, onToggle }: ThemeToggleProps) {
  const reduceMotion = useReducedMotion();
  const isDark = theme === 'dark';

  return (
    <motion.button
      type="button"
      className="tl-theme"
      data-theme={theme}
      aria-label={isDark ? 'Switch to light mode' : 'Switch to dark mode'}
      title={isDark ? 'Light mode' : 'Dark mode'}
      onClick={onToggle}
      whileTap={reduceMotion ? undefined : { scale: 0.96 }}
    >
      <motion.span
        className="tl-theme-icon"
        aria-hidden="true"
        initial={false}
        animate={reduceMotion
          ? { rotate: isDark ? 180 : 0, scale: 1 }
          : { rotate: isDark ? 180 : 0, scale: [0.85, 1.05, 1] }}
        transition={reduceMotion
          ? { duration: 0 }
          : { type: 'spring', stiffness: 200, damping: 12 }}
      >
        {isDark ? <Sun size={20} /> : <Moon size={20} />}
      </motion.span>
      <span className="tl-theme-label">{isDark ? 'Light mode' : 'Dark mode'}</span>
    </motion.button>
  );
}
