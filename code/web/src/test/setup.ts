import { cleanup } from "@testing-library/react";
import { afterEach } from "vitest";

// jsdom has the <dialog> element but not the methods that open and close it.
HTMLDialogElement.prototype.showModal ??= function (this: HTMLDialogElement) { this.open = true; };
HTMLDialogElement.prototype.close ??= function (this: HTMLDialogElement) { this.open = false; };

// Every test starts with a clean browser: nothing mounted, nothing stored, no history state.
afterEach(() => {
  cleanup();
  localStorage.clear();
  window.history.replaceState(null, "", "/");
});
