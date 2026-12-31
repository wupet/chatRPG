import "@fontsource-variable/figtree/index.css";
import "@fontsource-variable/source-serif-4/opsz.css";
import "./tokens.css";
import "./styles.css";

import { StrictMode } from "react";
import { createRoot } from "react-dom/client";

import { App } from "./App";
import { loadPreferences } from "./ui/preferences";

loadPreferences();
createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <App />
  </StrictMode>,
);
