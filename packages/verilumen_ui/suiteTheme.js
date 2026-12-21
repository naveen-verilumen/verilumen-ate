// Browsers expose an iframe's color-scheme as the embedded document's
// preferred scheme, even when the suite serves each tool on its own port.
if (window.parent !== window) {
  const light = window.matchMedia("(prefers-color-scheme: light)");
  const applyScheme = () => {
    const root = document.documentElement;
    root.dataset.theme = light.matches ? "light" : "dark";
    root.classList.toggle("dark", !light.matches);
    root.classList.toggle("light", light.matches);
  };
  applyScheme();
  light.addEventListener("change", applyScheme);
}
