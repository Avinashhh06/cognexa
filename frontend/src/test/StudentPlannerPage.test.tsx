import React from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { StudentPlannerPage } from "../pages/student/StudentPlannerPage";
import * as api from "../lib/api";

vi.mock("../lib/api", async () => {
  const actual = await vi.importActual<typeof import("../lib/api")>("../lib/api");
  return {
    ...actual,
    apiRequest: vi.fn(),
  };
});

function renderPlanner() {
  const qc = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  return render(
    <QueryClientProvider client={qc}>
      <StudentPlannerPage />
    </QueryClientProvider>
  );
}

describe("StudentPlannerPage", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("sends selected weekly hours and preferred days and displays budget vs planned minutes", async () => {
    const mockReq = vi.mocked(api.apiRequest);
    const generatedPlan = {
      id: "plan-1",
      learner_id: "u1",
      curriculum_id: null,
      is_active: true,
      created_at: "2026-12-12T00:00:00Z",
      items: [
        {
          id: "i1",
          topic_id: "t1",
          position: 1,
          title: "Tue: Algorithms (targeted_practice)",
          scheduled_for: "2026-12-15",
          estimated_minutes: 60,
          status: "pending" as const,
        },
        {
          id: "i2",
          topic_id: "t2",
          position: 2,
          title: "Thu: Recursion (diagnostic)",
          scheduled_for: "2026-12-17",
          estimated_minutes: 60,
          status: "pending" as const,
        },
      ],
    };

    let activePlan: typeof generatedPlan | null = null;
    mockReq.mockImplementation(async (path: string, opts?: RequestInit) => {
      if (path === "/study-plans/active") return activePlan;
      if (path === "/curricula") return [];
      if (path === "/study-plans/generate" && opts?.method === "POST") {
        activePlan = generatedPlan;
        return generatedPlan;
      }
      return null;
    });

    renderPlanner();
    const hoursInput = await screen.findByLabelText(/Weekly Hours Available/i);
    fireEvent.change(hoursInput, { target: { value: "6" } });

    // Toggle Tue on, Mon off
    fireEvent.click(screen.getByRole("button", { name: "Tue" }));
    fireEvent.click(screen.getByRole("button", { name: "Mon" }));
    fireEvent.click(screen.getByRole("button", { name: /Generate Weekly Plan/i }));

    await waitFor(() => {
      expect(mockReq).toHaveBeenCalledWith(
        "/study-plans/generate",
        expect.objectContaining({
          method: "POST",
          body: JSON.stringify({
            available_hours_per_week: 6,
            preferred_days: ["Tue", "Wed", "Fri"],
            curriculum_id: null,
          }),
        })
      );
    });

    expect(await screen.findByText(/Planned: 120 min \/ Budget: 360 min/i)).toBeInTheDocument();
    expect(screen.getByText("targeted_practice")).toBeInTheDocument();
  });

  it("displays ErrorBanner when plan generation fails", async () => {
    const mockReq = vi.mocked(api.apiRequest);
    mockReq.mockImplementation(async (path: string, opts?: RequestInit) => {
      if (path === "/study-plans/active") return null;
      if (path === "/curricula") return [];
      if (path === "/study-plans/generate" && opts?.method === "POST") {
        throw new Error("Planner service unavailable");
      }
      return null;
    });

    renderPlanner();
    fireEvent.click(await screen.findByRole("button", { name: /Generate Weekly Plan/i }));
    expect(await screen.findByRole("alert")).toHaveTextContent(/Planner service unavailable/i);
  });

  it("immediately updates first item status from PATCH response and disables only the pending item's button", async () => {
    const mockReq = vi.mocked(api.apiRequest);
    const initialPlan = {
      id: "plan-1",
      learner_id: "u1",
      curriculum_id: null,
      is_active: true,
      created_at: "2026-12-12T00:00:00Z",
      items: [
        {
          id: "i1",
          topic_id: "t1",
          position: 1,
          title: "Mon: Algebra (diagnostic)",
          scheduled_for: "2026-12-14",
          estimated_minutes: 30,
          status: "pending" as "pending" | "in_progress" | "done",
        },
        {
          id: "i2",
          topic_id: "t2",
          position: 2,
          title: "Wed: Geometry (targeted_practice)",
          scheduled_for: "2026-12-16",
          estimated_minutes: 45,
          status: "pending" as "pending" | "in_progress" | "done",
        },
      ],
    };

    let resolvePatch!: (value: typeof initialPlan.items[number]) => void;
    const patchPromise = new Promise<typeof initialPlan.items[number]>((resolve) => {
      resolvePatch = resolve;
    });
    // Keep post-invalidation refetch pending so we verify immediate cache update from PATCH response.
    let activeFetches = 0;
    const pendingRefetch = new Promise<typeof initialPlan>(() => {});

    mockReq.mockImplementation(async (path: string, opts?: RequestInit) => {
      if (path === "/study-plans/active") {
        activeFetches += 1;
        return activeFetches === 1 ? initialPlan : pendingRefetch;
      }
      if (path === "/curricula") return [];
      if (path === "/study-plans/items/i1" && opts?.method === "PATCH") {
        return patchPromise;
      }
      return null;
    });

    renderPlanner();

    expect(await screen.findByText("Mon: Algebra (diagnostic)")).toBeInTheDocument();
    expect(screen.getByText("Wed: Geometry (targeted_practice)")).toBeInTheDocument();

    const buttons = screen.getAllByRole("button", { name: "Mark Done" });
    expect(buttons).toHaveLength(2);

    fireEvent.click(buttons[0]);

    await waitFor(() => {
      expect(buttons[0]).toBeDisabled();
    });
    expect(buttons[1]).not.toBeDisabled();

    resolvePatch({
      ...initialPlan.items[0],
      status: "done",
    });

    await waitFor(() => {
      expect(screen.getByText("done")).toBeInTheDocument();
      expect(screen.getAllByRole("button", { name: "Mark Done" })).toHaveLength(1);
    });

    expect(screen.getByText("pending")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Mark Done" })).not.toBeDisabled();
  });
});
