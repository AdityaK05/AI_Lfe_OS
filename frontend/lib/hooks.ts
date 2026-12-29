"use client";

import { useCallback, useMemo, useRef, useState, useSyncExternalStore } from "react";
import useSWR from "swr";
import { createApi, toApiError, type Api, type ApiError } from "./api";
import { useAppAuth } from "./auth";

export function useApi(): Api {
  const { getToken } = useAppAuth();
  return useMemo(() => createApi(getToken), [getToken]);
}

export interface Resource<T> {
  data: T | undefined;
  error: ApiError | undefined;
  updatedAt: Date | undefined;
  isValidating: boolean;
  reload: () => Promise<unknown>;
}

export function useResource<T>(key: string, load: (api: Api) => Promise<T>, refreshInterval = 0): Resource<T> {
  const api = useApi();
  const { userId } = useAppAuth();
  const { data, error, isValidating, mutate } = useSWR(
    [userId ?? "local", key],
    async () => ({ value: await load(api), at: new Date() }),
    { refreshInterval, shouldRetryOnError: false, keepPreviousData: true },
  );
  const reload = useCallback(() => mutate(), [mutate]);

  return {
    data: data?.value,
    error: error ? toApiError(error) : undefined,
    updatedAt: data?.at,
    isValidating,
    reload,
  };
}

export function useSubmit() {
  const lock = useRef(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<ApiError | null>(null);

  const run = useCallback(async (work: () => Promise<unknown>): Promise<boolean> => {
    if (lock.current) return false;
    lock.current = true;
    setBusy(true);
    setError(null);
    try {
      await work();
      return true;
    } catch (caught) {
      setError(toApiError(caught));
      return false;
    } finally {
      lock.current = false;
      setBusy(false);
    }
  }, []);

  const clearError = useCallback(() => setError(null), []);

  return { busy, error, run, clearError };
}

const subscribeOnline = (notify: () => void) => {
  window.addEventListener("online", notify);
  window.addEventListener("offline", notify);
  return () => {
    window.removeEventListener("online", notify);
    window.removeEventListener("offline", notify);
  };
};

export function useOnline(): boolean {
  return useSyncExternalStore(subscribeOnline, () => navigator.onLine, () => true);
}

const subscribeNever = () => () => {};

export function useMounted(): boolean {
  return useSyncExternalStore(subscribeNever, () => true, () => false);
}
