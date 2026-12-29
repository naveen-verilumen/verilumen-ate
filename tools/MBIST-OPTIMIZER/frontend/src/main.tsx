import React from "react";
import ReactDOM from "react-dom/client";
import { App } from "./App";
import { applyDarkTheme } from "./utils/embed";
import "./index.css";

// Keep Deep Silicon Dark in standalone and ?embed=1 iframe modes.
applyDarkTheme();

ReactDOM.createRoot(document.getElementById("root")!).render(
  <React.StrictMode>
    <App />
  </React.StrictMode>,
);
