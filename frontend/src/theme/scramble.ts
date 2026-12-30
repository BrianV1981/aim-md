import React, { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from "react";

/**
 * Canonical A.I.M. Matrix Character Scramble engine ported verbatim from
 * aim-grammar/scramble.ts & aim-mobile-backup AimMatrixScramble.kt.
 *
 * Dispatch (`MatrixPulseDispatchContext`) is separated from tick subscription
 * (`MatrixTickContext`) so pulsing a button never re-renders components that
 * only dispatch pulses (e.g. the 3-pane App shell and CodeMirror host).
 */
export const SCRAMBLE_CHARS = "01ABCDEF/>_#$%&*+=?AIM";
export const TICK_MS = 22;
export const DEFAULT_STEP = 0.62;
export const BUTTON_STEP = 1.05;

export function computeScrambleFrame(text: string, doneChars: number): string {
  if (!text) return "";
  const locked = Math.max(0, Math.floor(doneChars));
  if (locked >= text.length) return text;
  let out = "";
  for (let idx = 0; idx < text.length; idx++) {
    const ch = text[idx];
    if (ch === " " || ch === "\n" || ch === "\t" || idx < locked) {
      out += ch;
    } else {
      const charIdx = (idx * 11 + locked * 5) % SCRAMBLE_CHARS.length;
      out += SCRAMBLE_CHARS[charIdx];
    }
  }
  return out;
}

export interface MatrixScrambleContextValue {
  globalTick: number;
  pulseMatrix: () => void;
}

const noopPulse = () => {};
const MatrixPulseDispatchContext = createContext<() => void>(noopPulse);
const MatrixTickContext = createContext<number>(0);

export const MatrixScrambleProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [globalTick, setGlobalTick] = useState(0);
  const pulseMatrix = useCallback(() => {
    setGlobalTick((prev) => prev + 1);
  }, []);

  return React.createElement(
    MatrixPulseDispatchContext.Provider,
    { value: pulseMatrix },
    React.createElement(MatrixTickContext.Provider, { value: globalTick }, children)
  );
};

export function useMatrixPulseDispatch(): () => void {
  return useContext(MatrixPulseDispatchContext);
}

export function useMatrixGlobalTick(): number {
  return useContext(MatrixTickContext);
}

export function useMatrixPulse(): MatrixScrambleContextValue {
  const globalTick = useContext(MatrixTickContext);
  const pulseMatrix = useContext(MatrixPulseDispatchContext);
  return useMemo(() => ({ globalTick, pulseMatrix }), [globalTick, pulseMatrix]);
}

export function useScrambleText(
  text: string,
  triggerKey: number,
  options?: { scrambleOnMount?: boolean; stepIncrement?: number }
): string {
  const scrambleOnMount = options?.scrambleOnMount ?? false;
  const stepIncrement = Math.max(0.15, options?.stepIncrement ?? DEFAULT_STEP);
  const [rendered, setRendered] = useState(text);
  const mountedRef = useRef(false);

  useEffect(() => {
    if (!text) {
      setRendered("");
      mountedRef.current = true;
      return;
    }
    if (!mountedRef.current && !scrambleOnMount) {
      mountedRef.current = true;
      setRendered(text);
      return;
    }
    mountedRef.current = true;
    let step = 0;
    const timer = window.setInterval(() => {
      const done = Math.floor(step);
      if (done >= text.length) {
        setRendered(text);
        window.clearInterval(timer);
        return;
      }
      setRendered(computeScrambleFrame(text, done));
      step += stepIncrement;
    }, TICK_MS);

    return () => window.clearInterval(timer);
  }, [text, triggerKey, scrambleOnMount, stepIncrement]);

  return rendered;
}
