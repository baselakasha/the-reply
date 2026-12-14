import { useEffect, useState } from "react";

export interface AppConfig {
  /** Server setting GENTLE_ONLY: when true, readers only ever see light stories and get no switch. */
  gentleOnly: boolean;
}

/** null until the server has answered. Until then the Gentle switch stays hidden. */
export function useConfig(): AppConfig | null {
  const [config, setConfig] = useState<AppConfig | null>(null);
  useEffect(() => {
    fetch("/api/config")
      .then((r) => (r.ok ? r.json() : Promise.reject(new Error(String(r.status)))))
      .then((c: AppConfig) => setConfig(c))
      // If the config cannot be read, stay on the safe side: gentle only.
      .catch(() => setConfig({ gentleOnly: true }));
  }, []);
  return config;
}
