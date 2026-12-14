import { useCallback, useState } from "react";

const KEY = "reply.gentle";

/** The Gentle edition switch, remembered in this browser only. */
export function useGentle() {
  const [gentle, setGentle] = useState(() => localStorage.getItem(KEY) === "1");
  const toggle = useCallback(() => {
    setGentle((g) => {
      localStorage.setItem(KEY, g ? "0" : "1");
      return !g;
    });
  }, []);
  return { gentle, toggle };
}
