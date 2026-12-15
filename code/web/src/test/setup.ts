import { cleanup } from "@testing-library/react";
import { afterEach } from "vitest";

// Every test starts with a clean browser: nothing mounted, nothing stored, no history state.
afterEach(() => {
  cleanup();
  localStorage.clear();
  window.history.replaceState(null, "", "/");
});
