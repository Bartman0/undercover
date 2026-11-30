import { useEffect, useState } from "react";
import { getJson } from "./api";

/** Load JSON from the API, and again every `refreshMs` if it's above 0. */
export function useJson<T>(
  path: string,
  refreshMs = 0,
): { data: T | undefined; setData: (value: T) => void } {
  const [data, setData] = useState<T>();

  useEffect(() => {
    let active = true;
    const load = () => {
      void getJson<T>(path).then((value) => {
        if (active) setData(value);
      });
    };
    load();
    const timer = refreshMs > 0 ? setInterval(load, refreshMs) : undefined;
    return () => {
      active = false;
      clearInterval(timer);
    };
  }, [path, refreshMs]);

  return { data, setData };
}
