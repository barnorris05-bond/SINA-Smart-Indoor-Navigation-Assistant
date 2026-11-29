import { useCallback, useEffect, useRef, useState } from 'react';
import type { Decision, NotchState } from '../types/notch';

const AUTO_COLLAPSE_MS = 6000;

type Base = 'idle' | 'activating' | 'listening';

/**
 * Collapsed pill <-> expanded HUD, with urgent override:
 * decision === STOP forces `emergency_stop` and auto-expands. If the HUD was
 * opened automatically, it collapses again after the hazard has been clear a while.
 */
export function useNotchState(decision: Decision | null, initialBase: Base = 'idle') {
  const [base, setBase] = useState<Base>(initialBase);
  const [diagnosticOpen, setDiagnosticOpen] = useState(false);
  const autoOpened = useRef(false);
  const timer = useRef<number | null>(null);
  const baseRef = useRef<Base>(initialBase);
  baseRef.current = base;

  const clear = useCallback(() => {
    if (timer.current !== null) {
      window.clearTimeout(timer.current);
      timer.current = null;
    }
  }, []);

  const toggle = useCallback(() => {
    clear();
    autoOpened.current = false;
    if (baseRef.current === 'idle') {
      setBase('activating');
      timer.current = window.setTimeout(() => setBase('listening'), 700);
    } else {
      setBase('idle');
    }
  }, [clear]);

  const collapse = useCallback(() => {
    clear();
    autoOpened.current = false;
    setBase('idle');
  }, [clear]);

  const expand = useCallback(() => {
    clear();
    autoOpened.current = false;
    setBase('listening');
  }, [clear]);

  // Urgent STOP: expand immediately.
  useEffect(() => {
    if (decision === 'STOP') {
      clear();
      if (base === 'idle' || base === 'activating') {
        autoOpened.current = true;
        setBase('listening');
      }
    } else if (autoOpened.current && base === 'listening') {
      clear();
      timer.current = window.setTimeout(() => {
        autoOpened.current = false;
        setBase('idle');
      }, AUTO_COLLAPSE_MS);
    }
    return clear;
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [decision]);

  useEffect(() => clear, [clear]);

  const state: NotchState = decision === 'STOP' && base !== 'idle' ? 'emergency_stop' : base;
  return { state, diagnosticOpen, setDiagnosticOpen, toggle, collapse, expand };
}
