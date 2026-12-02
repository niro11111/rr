"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { api } from "./api";

/** Minimal data hook: fetch on mount, optional polling, manual reload. */
export function useApi<T = any>(path: string | null, opts: { poll?: number } = {}) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<unknown>(null);
  const [loadedPath, setLoadedPath] = useState<string | null>(null);
  const loading = !!path && loadedPath !== path;
  const seq = useRef(0);

  // State is only set inside promise callbacks, never synchronously in the effect body.
  const load = useCallback((): Promise<void> => {
    if (!path) return Promise.resolve();
    const my = ++seq.current;
    return api<T>(path).then(
      (d) => {
        if (my !== seq.current) return;
        setData(d);
        setError(null);
        setLoadedPath(path);
      },
      (e) => {
        if (my !== seq.current) return;
        setError(e);
        setLoadedPath(path);
      },
    );
  }, [path]);

  useEffect(() => {
    load();
    if (!opts.poll) return;
    const t = setInterval(() => {
      if (document.visibilityState === "visible") load();
    }, opts.poll);
    return () => clearInterval(t);
  }, [load, opts.poll]);

  return { data, error, loading, reload: load, setData };
}

/** Wrap an async action with busy/error state. */
export function useAction() {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const run = useCallback(async <R,>(fn: () => Promise<R>): Promise<R | undefined> => {
    setBusy(true);
    setError(null);
    try {
      return await fn();
    } catch (e) {
      setError(e);
      return undefined;
    } finally {
      setBusy(false);
    }
  }, []);
  return { busy, error, run, setError };
}
