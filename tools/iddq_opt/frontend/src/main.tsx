import "../../../../packages/verilumen_ui/suiteTheme.js";
import { createRoot } from "react-dom/client";
import App from "./App";
import "./index.css";

if (new URLSearchParams(window.location.search).get("embed") === "1") {
  document.documentElement.dataset.theme = "dark";
  document.documentElement.classList.add("dark");
  document.documentElement.classList.remove("light");
}

createRoot(document.getElementById("root")!).render(<App />);
