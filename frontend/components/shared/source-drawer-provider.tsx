"use client";

import { createContext, useCallback, useContext, useMemo, useRef, useState } from "react";
import type { Source } from "@shared/schemas";
import { SourceDrawer } from "./source-drawer";

export interface SourceTarget {
  label: string;
  value: number;
  unit: string;
  source: Source;
  needsReview: boolean;
}

interface SourceDrawerContextValue {
  target: SourceTarget | null;
  openSource: (target: SourceTarget, trigger?: HTMLElement | null) => void;
  closeSource: () => void;
}

const SourceDrawerContext = createContext<SourceDrawerContextValue | null>(null);

export function useSourceDrawer(): SourceDrawerContextValue {
  const context = useContext(SourceDrawerContext);
  if (!context) {
    throw new Error("useSourceDrawer must be used inside SourceDrawerProvider");
  }
  return context;
}

export function isSameSource(a: SourceTarget | null, b: SourceTarget): boolean {
  return (
    a !== null &&
    a.label === b.label &&
    a.source.passageId === b.source.passageId &&
    a.source.quote === b.source.quote
  );
}

interface Props {
  runId: string;
  children: React.ReactNode;
}

export function SourceDrawerProvider({ runId, children }: Props) {
  const [target, setTarget] = useState<SourceTarget | null>(null);
  const triggerRef = useRef<HTMLElement | null>(null);

  const openSource = useCallback(
    (next: SourceTarget, trigger?: HTMLElement | null) => {
      triggerRef.current = trigger ?? null;
      setTarget(next);
    },
    [],
  );

  const closeSource = useCallback(() => {
    setTarget(null);
    triggerRef.current?.focus();
  }, []);

  const value = useMemo(
    () => ({ target, openSource, closeSource }),
    [target, openSource, closeSource],
  );

  return (
    <SourceDrawerContext.Provider value={value}>
      {children}
      <SourceDrawer runId={runId} target={target} onClose={closeSource} />
    </SourceDrawerContext.Provider>
  );
}
