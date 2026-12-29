import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import HomePage from "./app/page";
import { Providers } from "./app/providers";
import "@fontsource/space-grotesk/500.css";
import "@fontsource/space-grotesk/700.css";
import "@fontsource/ibm-plex-sans/400.css";
import "@fontsource/ibm-plex-sans/600.css";
import "@fontsource/jetbrains-mono/400.css";
import "./app/globals.css";

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <Providers>
      <HomePage />
    </Providers>
  </StrictMode>,
);
