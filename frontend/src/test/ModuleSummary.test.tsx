import React from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { StudentCurriculumPage } from "../pages/student/StudentCurriculumPage";
import { TeacherDashboard } from "../pages/teacher/TeacherDashboard";
import * as api from "../lib/api";

vi.mock("../lib/api", async () => {
  const actual = await vi.importActual<typeof import("../lib/api")>("../lib/api");
  return {
    ...actual,
    apiRequest: vi.fn(),
  };
});

function renderWithClient(node: React.ReactElement) {
  const qc = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  return render(<QueryClientProvider client={qc}>{node}</QueryClientProvider>);
}

describe("Module Summary UI Integration", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("displays module summaries and fallback state on StudentCurriculumPage", async () => {
    const mockReq = vi.mocked(api.apiRequest);
    mockReq.mockImplementation(async (path: string) => {
      if (path === "/subjects") return [{ id: "sub-1", name: "Machine Learning", code: "ML", description: null }];
      if (path === "/curricula") {
        return [
          {
            id: "cur-1",
            subject_id: "sub-1",
            owner_id: "t-1",
            title: "ML Foundations",
            description: "Intro curriculum",
            status: "approved",
            created_at: "2026-12-14T00:00:00Z",
            chapters: [
              {
                id: "ch-1",
                title: "Introduction to Machine Learning",
                summary: "Covers supervised and unsupervised learning with classification and regression.",
                position: 1,
                topics: [
                  {
                    id: "top-1",
                    chapter_id: "ch-1",
                    title: "Supervised Learning",
                    description: "Labeled data training",
                    position: 1,
                    estimated_minutes: 30,
                    difficulty: "beginner",
                    outcomes: [],
                  },
                ],
              },
              {
                id: "ch-2",
                title: "Unsupervised Methods",
                summary: null,
                position: 2,
                topics: [],
              },
            ],
          },
        ];
      }
      if (path === "/curricula/cur-1/topics") return [];
      return [];
    });

    renderWithClient(<StudentCurriculumPage />);

    const curBtn = await screen.findByText("ML Foundations");
    fireEvent.click(curBtn);

    expect(await screen.findByText("Module 1: Introduction to Machine Learning")).toBeInTheDocument();
    expect(screen.getByText("Covers supervised and unsupervised learning with classification and regression.")).toBeInTheDocument();
    expect(screen.getByText("Module summary is not available yet.")).toBeInTheDocument();
  });

  it("generates a chapter summary and handles insufficient-context/error state on TeacherDashboard", async () => {
    const mockReq = vi.mocked(api.apiRequest);
    const cur = {
      id: "cur-1",
      subject_id: "sub-1",
      owner_id: "t-1",
      title: "ML Foundations",
      description: "Intro curriculum",
      status: "draft" as const,
      version_number: 1,
      created_at: "2026-12-14T00:00:00Z",
      chapters: [
        {
          id: "ch-1",
          title: "Introduction to Machine Learning",
          summary: null as string | null,
          position: 1,
          topics: [
            {
              id: "top-1",
              chapter_id: "ch-1",
              title: "Supervised Learning",
              description: "Labeled examples",
              position: 1,
              estimated_minutes: 30,
              difficulty: "beginner",
              outcomes: [],
            },
          ],
        },
        {
          id: "ch-2",
          title: "Empty Chapter",
          summary: null as string | null,
          position: 2,
          topics: [],
        },
      ],
    };

    mockReq.mockImplementation(async (path: string, opts?: RequestInit) => {
      if (path === "/subjects") return [{ id: "sub-1", name: "Machine Learning", code: "ML", description: null }];
      if (path === "/curricula") return [cur];
      if (path === "/curricula/cur-1") return cur;
      if (path === "/assignments" || path === "/documents" || path === "/ai/runs") return [];
      if (path === "/curricula/cur-1/chapters/ch-1/summarize" && opts?.method === "POST") {
        return {
          module_id: "ch-1",
          summary: "This module introduces supervised learning using labeled examples.",
          status: "success",
          source: "module_only",
          citations: [],
        };
      }
      if (path === "/curricula/cur-1/chapters/ch-2/summarize" && opts?.method === "POST") {
        return {
          module_id: "ch-2",
          summary: null,
          status: "insufficient_context",
          source: "none",
          citations: [],
          reason: "More content is required to summarize this module.",
        };
      }
      return null;
    });

    renderWithClient(<TeacherDashboard />);

    const curItem = await screen.findByText("ML Foundations");
    fireEvent.click(curItem);

    const genButtons = await screen.findAllByRole("button", { name: "Generate Summary" });
    expect(genButtons).toHaveLength(2);

    fireEvent.click(genButtons[0]);
    expect(await screen.findByText("This module introduces supervised learning using labeled examples.")).toBeInTheDocument();

    fireEvent.click(genButtons[1]);
    await waitFor(() => {
      expect(screen.getByText("More content is required to summarize this module.")).toBeInTheDocument();
    });
  });
});
