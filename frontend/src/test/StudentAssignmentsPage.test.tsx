import React from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { StudentAssignmentsPage } from "../pages/student/StudentAssignmentsPage";
import * as api from "../lib/api";

vi.mock("../lib/api", async () => {
  const actual = await vi.importActual<typeof import("../lib/api")>("../lib/api");
  return {
    ...actual,
    apiRequest: vi.fn(),
  };
});

function renderAssignments() {
  const qc = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  return render(
    <QueryClientProvider client={qc}>
      <StudentAssignmentsPage />
    </QueryClientProvider>
  );
}

describe("StudentAssignmentsPage", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("displays assessment title, score, submission date, and status in Assessment Results", async () => {
    const mockReq = vi.mocked(api.apiRequest);
    const submittedIso = "2026-12-10T14:30:00Z";
    const expectedDate = new Date(submittedIso).toLocaleString();

    mockReq.mockImplementation(async (path: string) => {
      if (path === "/assignments") return [];
      if (path === "/learners/me/results") {
        return [
          {
            id: "ev-1",
            submission_id: "sub-1",
            assignment_id: "asgn-1",
            assignment_title: "Algebra Diagnostic Quiz",
            submitted_at: submittedIso,
            submission_status: "evaluated",
            score: 8,
            max_score: 10,
            evaluator: "hybrid",
            summary: "Strong work on linear equations.",
            feedback: [],
          },
          {
            id: "ev-2",
            submission_id: "sub-2",
            assignment_id: null,
            assignment_title: null,
            submitted_at: null,
            submission_status: null,
            score: 5,
            max_score: 5,
            evaluator: "deterministic",
            summary: "All correct.",
            feedback: [],
          },
        ];
      }
      return [];
    });

    renderAssignments();

    await waitFor(() => {
      expect(screen.getByText("Algebra Diagnostic Quiz")).toBeInTheDocument();
    });

    expect(screen.getByText("8 / 10 pts")).toBeInTheDocument();
    expect(screen.getByText(`Submitted: ${expectedDate}`)).toBeInTheDocument();
    expect(screen.getByText("Strong work on linear equations.")).toBeInTheDocument();
    expect(screen.getByText("Untitled Assessment")).toBeInTheDocument();
    expect(screen.getByText("5 / 5 pts")).toBeInTheDocument();
    expect(screen.getByText("Submitted: Date unavailable")).toBeInTheDocument();
    expect(screen.getAllByText("evaluated").length).toBeGreaterThanOrEqual(2);
  });

  it("shows immediate evaluation result with assignment title after submission", async () => {
    const mockReq = vi.mocked(api.apiRequest);
    const submittedIso = "2026-12-12T09:15:00Z";
    const assignment = {
      id: "asgn-99",
      title: "Physics Kinematics Quiz",
      description: "Velocity and acceleration",
      assignment_type: "quiz",
      status: "published",
      max_score: 5,
      questions: [
        {
          id: "q-1",
          position: 1,
          question_type: "mcq",
          prompt: "Unit of acceleration?",
          points: 5,
          options: [
            { id: "opt-1", text: "m/s" },
            { id: "opt-2", text: "m/s^2" },
          ],
        },
      ],
    };

    const evaluation = {
      id: "ev-99",
      submission_id: "sub-99",
      assignment_id: "asgn-99",
      assignment_title: "Physics Kinematics Quiz",
      submitted_at: submittedIso,
      submission_status: "evaluated",
      score: 5,
      max_score: 5,
      evaluator: "deterministic",
      summary: "Correct unit selected.",
      feedback: [],
    };

    let storedResults: (typeof evaluation)[] = [];
    mockReq.mockImplementation(async (path: string, opts?: RequestInit) => {
      if (path === "/assignments") return [assignment];
      if (path === "/assignments/asgn-99") return assignment;
      if (path === "/learners/me/results") return storedResults;
      if (path === "/assignments/asgn-99/submit" && opts?.method === "POST") {
        return {
          id: "sub-99",
          assignment_id: "asgn-99",
          student_id: "stu-1",
          status: "submitted",
          submitted_at: submittedIso,
        };
      }
      if (path === "/submissions/sub-99/evaluate" && opts?.method === "POST") {
        storedResults = [evaluation];
        return evaluation;
      }
      return null;
    });

    renderAssignments();

    await waitFor(() => {
      expect(screen.getByText("Physics Kinematics Quiz")).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole("button", { name: "Start" }));

    await waitFor(() => {
      expect(screen.getByText(/Unit of acceleration\?/)).toBeInTheDocument();
    });

    fireEvent.click(screen.getByLabelText("m/s^2"));
    fireEvent.click(screen.getByRole("button", { name: "Submit Assignment" }));

    await waitFor(() => {
      expect(screen.getByText("Correct unit selected.")).toBeInTheDocument();
    });

    expect(screen.getByText("5 / 5 pts")).toBeInTheDocument();
    expect(screen.getByText("evaluated")).toBeInTheDocument();
  });
});
