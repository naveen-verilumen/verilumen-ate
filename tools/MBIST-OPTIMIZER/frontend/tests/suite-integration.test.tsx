import { VL_COLORS } from "@verilumen/ui/chartTheme";
import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it } from "vitest";
import { CHART, tick, tooltipStyle } from "../src/features/dashboard/chartTheme";
import { AppLayout } from "../src/layouts/AppLayout";
import { applyDarkTheme, isEmbedMode } from "../src/utils/embed";

afterEach(() => {
  window.history.replaceState(null, "", "/");
});

describe("Verilumen suite integration", () => {
  it("forces the dark theme", () => {
    const root = document.documentElement;
    root.className = "light";
    root.setAttribute("data-theme", "light");
    applyDarkTheme(root);
    expect(root).toHaveClass("dark");
    expect(root).not.toHaveClass("light");
    expect(root).toHaveAttribute("data-theme", "dark");
  });

  it("detects ?embed=1", () => {
    expect(isEmbedMode("?embed=1")).toBe(true);
    expect(isEmbedMode("?embed=0")).toBe(false);
    expect(isEmbedMode("")).toBe(false);
  });

  it("keeps every feature reachable when embedded", () => {
    window.history.replaceState(null, "", "/?embed=1");
    const { container } = render(
      <MemoryRouter>
        <AppLayout>
          <p>content</p>
        </AppLayout>
      </MemoryRouter>,
    );
    expect(container.firstElementChild).toHaveAttribute("data-embed", "1");
    expect(screen.getByRole("link", { name: "Overview" })).toHaveAttribute("href", "/");
    expect(screen.getByRole("link", { name: "Power-Aware Scheduling" })).toHaveAttribute("href", "/scheduling");
    expect(screen.getByRole("link", { name: "Fault Analysis" })).toHaveAttribute("href", "/fault-risk");
  });

  it("uses the shared chart theme", () => {
    expect(CHART.primary).toBe(VL_COLORS.cyan);
    expect(CHART.panel).toBe(VL_COLORS.panel);
    expect(tooltipStyle.backgroundColor).toBe(VL_COLORS.panel);
    expect(tick.fill).toBe(VL_COLORS.muted);
  });
});
