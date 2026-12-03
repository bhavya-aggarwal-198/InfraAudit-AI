import { render, screen } from "@testing-library/react";
import { describe, it, expect, vi } from "vitest";
import App from "./App";

describe("InfraAudit AI Console", () => {
  it("renders main application navigation and disclaimer", () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue({
        ok: true,
        json: async () => [],
      })
    );
    render(<App />);
    expect(screen.getByText("InfraAudit AI")).toBeTruthy();
    expect(screen.getByText("Project Overview")).toBeTruthy();
    expect(screen.getByText("Audit & Findings")).toBeTruthy();
  });
});
