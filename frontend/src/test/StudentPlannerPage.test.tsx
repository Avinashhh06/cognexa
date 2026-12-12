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
});
