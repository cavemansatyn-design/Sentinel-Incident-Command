import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import {
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
} from "@testing-library/react";
import { App } from "./main";

const result = (body: unknown, status = 200) =>
  new Response(JSON.stringify(body), { status });
const fixtures: Record<string, unknown> = {
  "/scenarios": [{ id: "payment_timeout", label: "Payment Timeout" }],
  "/topology": { services: ["gateway"], edges: [] },
  "/incidents": [],
  "/settings": { model: null },
  "/audit": [],
};
beforeEach(() => {
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string, options?: RequestInit) => {
      const path = url.replace("/api/v1", "");
      if (options?.method === "POST")
        return result({ message: "Synthetic target unavailable" }, 503);
      return result(fixtures[path] ?? []);
    }),
  );
});
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

describe("incident console", () => {
  it("shows fixture launcher and gates viewer writes", async () => {
    render(<App />);
    await screen.findByRole("option", { name: "Payment Timeout" });
    const launch = screen.getByRole("button", {
      name: "Launch scenario",
    }) as HTMLButtonElement;
    expect(launch.disabled).toBe(false);
    fireEvent.change(screen.getByLabelText("Demo role"), {
      target: { value: "viewer" },
    });
    expect(launch.disabled).toBe(true);
  });

  it("renders server error and permits dismissal", async () => {
    render(<App />);
    await screen.findByRole("option", { name: "Payment Timeout" });
    fireEvent.click(screen.getByRole("button", { name: "Launch scenario" }));
    expect((await screen.findByRole("alert")).textContent).toContain(
      "Synthetic target unavailable",
    );
    fireEvent.click(screen.getByRole("button", { name: "Dismiss" }));
    await waitFor(() => expect(screen.queryByRole("alert")).toBeNull());
  });
});
