export function isEmbedMode(search: string = window.location.search): boolean {
  return new URLSearchParams(search).get("embed") === "1";
}

export function applyDarkTheme(root: HTMLElement = document.documentElement): void {
  root.classList.remove("light");
  root.classList.add("dark");
  root.setAttribute("data-theme", "dark");
}
