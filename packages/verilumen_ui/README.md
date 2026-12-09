# `@verilumen/ui` — Shared Verilumen Design System

Single source of truth for the **Deep Silicon Dark** (`#05080e`) visual design system matching `tools/ate_frontend`.

## Contents

- `fonts/` — Bundled offline `.woff2` fonts (`IBM Plex Sans`, `Space Grotesk`, `JetBrains Mono`) so no internet CDN calls are needed.
- `fonts.css` — Local `@font-face` declarations.
- `theme.css` — Canonical CSS variables (`--bg`, `--panel`, `--panel-2`, `--line`, `--cyan`, `--green`, `--amber`, `--red`, `--violet`) and `.vl-*` surface/typography/button primitives.
- `tailwind.css` — Tailwind CSS v4 entry (`@import "tailwindcss"`, `@theme inline`, fonts, and theme tokens) for all React + Vite agent UIs.
- `chartTheme.ts` — Shared Recharts & Plotly dark color tokens and axis/tooltip styling.
