/// <reference types="vite/client" />

/** Release tag and short commit, injected at build time (see vite.config.ts). */
declare const __APP_VERSION__: string;
declare const __APP_COMMIT__: string;

declare module "*.module.css" {
  const classes: Record<string, string>;
  export default classes;
}
