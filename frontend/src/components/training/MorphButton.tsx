import { useState, type ReactNode } from 'react';
import {
  AnimatePresence,
  motion,
  useReducedMotion,
  type HTMLMotionProps,
} from 'framer-motion';
import { Check, Send, type LucideIcon } from 'lucide-react';
import './morph-button.css';

type MorphButtonProps = Omit<HTMLMotionProps<'button'>, 'children'> & {
  children: ReactNode;
  icon?: LucideIcon;
  confirmed?: boolean;
};

export function MorphButton({
  children,
  icon: Icon = Send,
  confirmed = false,
  disabled,
  className = '',
  type = 'submit',
  ...props
}: MorphButtonProps) {
  const [isHovered, setIsHovered] = useState(false);
  const reduceMotion = useReducedMotion();
  const showCheck = confirmed || (isHovered && !disabled);

  return (
    <motion.button
      {...props}
      type={type}
      disabled={disabled}
      className={`tl-morph-button ${className}`.trim()}
      onHoverStart={() => setIsHovered(true)}
      onHoverEnd={() => setIsHovered(false)}
      whileHover={disabled || reduceMotion ? undefined : { scale: 1.02 }}
      whileTap={disabled || reduceMotion ? undefined : { scale: 0.96 }}
    >
      <span className="tl-morph-button-icon" aria-hidden="true">
        <AnimatePresence mode="popLayout" initial={false}>
          <motion.span
            key={showCheck ? 'check' : 'send'}
            className="tl-morph-button-icon-layer"
            initial={reduceMotion ? false : { scale: 0.5, opacity: 0 }}
            animate={{ scale: 1, opacity: 1 }}
            exit={{ scale: reduceMotion ? 1 : 0.5, opacity: 0 }}
            transition={reduceMotion
              ? { duration: 0 }
              : { type: 'spring', stiffness: 600, damping: 25 }}
          >
            {showCheck ? <Check size={16} /> : <Icon size={16} />}
          </motion.span>
        </AnimatePresence>
      </span>
      <span className="tl-morph-button-label">{children}</span>
    </motion.button>
  );
}
