import { render, screen } from "@testing-library/react";
import { describe, expect, it, beforeEach } from "vitest";
import { MemoryRouter } from "react-router-dom";
import { DashboardLayout } from "@/components/layout/DashboardLayout";
import { ThemeProvider, useTheme } from "@/state/ThemeContext";

function TestThemeConsumer() {
  const { theme } = useTheme();
  return <div data-testid="current-theme-val">{theme}</div>;
}

describe("ThemeContext & Toggle", () => {
  beforeEach(() => {
    localStorage.clear();
    document.documentElement.className = "";
  });

  it("defaults to dark theme when no preference in localStorage", () => {
    render(
      <ThemeProvider>
        <TestThemeConsumer />
      </ThemeProvider>
    );
    expect(screen.getByTestId("current-theme-val")).toHaveTextContent("dark");
    expect(document.documentElement.classList.contains("dark")).toBe(true);
  });

  it("leaves the theme switch to suite navigation", () => {
    render(
      <ThemeProvider>
        <MemoryRouter>
          <DashboardLayout />
        </MemoryRouter>
      </ThemeProvider>
    );
    expect(screen.queryByTestId("theme-toggle")).not.toBeInTheDocument();
  });

  it("restores previously saved theme from localStorage", () => {
    localStorage.setItem("dtl-theme", "light");
    render(
      <ThemeProvider>
        <TestThemeConsumer />
      </ThemeProvider>
    );
    expect(screen.getByTestId("current-theme-val")).toHaveTextContent("light");
    expect(document.documentElement.classList.contains("light")).toBe(true);
  });
});
