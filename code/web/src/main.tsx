import "@fontsource-variable/fraunces";
import "@fontsource-variable/fraunces/wght-italic.css";
import "@fontsource-variable/newsreader";
import "@fontsource-variable/newsreader/wght-italic.css";
import "@fontsource/ibm-plex-mono/latin-400.css";
import "@fontsource/ibm-plex-mono/latin-600.css";
import "@fontsource/reenie-beanie/latin-400.css";
import "@fontsource/unifrakturmaguntia/latin-400.css";
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { startAnalytics } from "./lib/analytics";
import { HomePage } from "./pages/HomePage";
import "./styles/tokens.css";
import "./styles/global.css";

console.log(`The Reply ${__APP_VERSION__} (${__APP_COMMIT__})`);

startAnalytics();

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <HomePage />
  </StrictMode>,
);
