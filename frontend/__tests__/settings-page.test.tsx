import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { ThemeProvider } from "next-themes";
import { describe, expect, it, beforeEach } from "vitest";

import SettingsPage from "@/app/(app)/settings/page";
import { getUserSettings } from "@/lib/user-settings";

function renderSettings() {
  return render(
    <ThemeProvider attribute="class">
      <SettingsPage />
    </ThemeProvider>
  );
}

beforeEach(() => {
  window.localStorage.clear();
});

describe("SettingsPage", () => {
  it("persists the compact-mode checkbox to lib/user-settings", async () => {
    const user = userEvent.setup();
    renderSettings();

    expect(getUserSettings().compact).toBe(false);

    await user.click(screen.getByRole("checkbox", { name: /compact mode/i }));

    expect(getUserSettings().compact).toBe(true);
  });

  it("persists a theme choice via next-themes", async () => {
    const user = userEvent.setup();
    renderSettings();

    await user.click(screen.getByRole("button", { name: "Dark" }));

    expect(window.localStorage.getItem("theme")).toBe("dark");
  });

  it("lists the documented keyboard shortcuts", () => {
    renderSettings();
    expect(screen.getByText("Ctrl/Cmd + K")).toBeInTheDocument();
    expect(screen.getByText("Ctrl/Cmd + /")).toBeInTheDocument();
  });
});
