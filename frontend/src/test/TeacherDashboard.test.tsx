import React from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { TeacherDashboard } from "../pages/teacher/TeacherDashboard";
import * as api from "../lib/api";

vi.mock("../lib/api", async () => {
  const actual = await vi.importActual<typeof import("../lib/api")>("../lib/api");
  return {
    ...actual,
    apiRequest: vi.fn(),
  };
});

function renderTeacher() {
  const qc = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  return render(
    <QueryClientProvider client={qc}>
      <TeacherDashboard />
    </QueryClientProvider>
  );
}

const SAMPLE_CURRICULUM = {
  id: "cur-1",
  subject_id: "sub-1",
  owner_id: "t-1",
  title: "Adaptive Physics Curriculum",
  description: "Generated draft covering mechanics.",
  status: "draft" as const,
  current_version_id: "ver-1",
  version_number: 1,
  created_at: "2026-01-01T00:00:00Z",
  chapters: [
    {
      id: "ch-1",
      title: "Kinematics",
      summary: "Motion in one dimension.",
      position: 1,
      topics: [
        {
          id: "top-1",
          chapter_id: "ch-1",
          title: "Velocity & Acceleration",
          description: "Rates of change of position.",
          position: 1,
          estimated_minutes: 45,
          difficulty: "intermediate",
          outcomes: ["Calculate average velocity", "Interpret velocity-time graphs"],
        },
      ],
    },
  ],
};

describe("TeacherDashboard Curriculum Draft Preview", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("opens and displays full draft details immediately after generation", async () => {
    const mockReq = vi.mocked(api.apiRequest);
    mockReq.mockImplementation(async (path: string, opts?: RequestInit) => {
      if (path === "/subjects") return [{ id: "sub-1", name: "Physics", code: "PHY", description: null }];
      if (path === "/curricula" && (!opts || !opts.method)) return [];
      if (path === "/assignments") return [];
      if (path === "/documents") return [];
      if (path === "/ai/runs") return [];
      if (path === "/ai/curricula/generate") return SAMPLE_CURRICULUM;
      if (path === "/curricula/cur-1") return SAMPLE_CURRICULUM;
      return [];
    });

    renderTeacher();
    const genBtn = await screen.findByRole("button", { name: /Generate Draft Curriculum/i });
    fireEvent.click(genBtn);

    expect(await screen.findByText(/Curriculum Draft Preview/i)).toBeInTheDocument();
    expect(await screen.findByText("Generated draft covering mechanics.")).toBeInTheDocument();
    expect(screen.getByText(/Chapter 1: Kinematics/i)).toBeInTheDocument();
    expect(screen.getByText("Motion in one dimension.")).toBeInTheDocument();
    expect(screen.getByText("Velocity & Acceleration")).toBeInTheDocument();
    expect(screen.getByText("45 min")).toBeInTheDocument();
    expect(screen.getByText("Calculate average velocity")).toBeInTheDocument();
  });

  it("opens an existing curriculum from the list when clicked", async () => {
    const mockReq = vi.mocked(api.apiRequest);
    mockReq.mockImplementation(async (path: string) => {
      if (path === "/subjects") return [{ id: "sub-1", name: "Physics", code: "PHY", description: null }];
      if (path === "/curricula") return [SAMPLE_CURRICULUM];
      if (path === "/assignments") return [];
      if (path === "/documents") return [];
      if (path === "/ai/runs") return [];
      if (path === "/curricula/cur-1") return SAMPLE_CURRICULUM;
      return [];
    });

    renderTeacher();
    const inspectBtn = await screen.findByRole("button", { name: /Inspect/i });
    fireEvent.click(inspectBtn);

    await waitFor(() => {
      expect(screen.getByText(/Curriculum Draft Preview/i)).toBeInTheDocument();
    });
    expect(await screen.findByText("Interpret velocity-time graphs")).toBeInTheDocument();
  });

  it("edits title, description, chapters, topics, outcomes, reorders, and saves draft without approving", async () => {
    const mockReq = vi.mocked(api.apiRequest);
    let savedPayload: any = null;
    const TWO_CHAPTERS = {
      ...SAMPLE_CURRICULUM,
      chapters: [
        SAMPLE_CURRICULUM.chapters[0],
        {
          id: "ch-2",
          title: "Dynamics",
          summary: "Forces and Newton's laws.",
          position: 2,
          topics: [
            {
              id: "top-2",
              chapter_id: "ch-2",
              title: "First Law",
              description: "Inertia",
              position: 1,
              estimated_minutes: 30,
              difficulty: "beginner",
              outcomes: ["State inertia"],
            },
            {
              id: "top-3",
              chapter_id: "ch-2",
              title: "Second Law",
              description: "F=ma",
              position: 2,
              estimated_minutes: 40,
              difficulty: "intermediate",
              outcomes: ["Apply F=ma"],
            },
          ],
        },
      ],
    };

    mockReq.mockImplementation(async (path: string, opts?: RequestInit) => {
      if (path === "/subjects") return [{ id: "sub-1", name: "Physics", code: "PHY", description: null }];
      if (path === "/curricula") return [savedPayload ? { ...TWO_CHAPTERS, ...savedPayload, version_number: 2, status: "draft" } : TWO_CHAPTERS];
      if (path === "/assignments") return [];
      if (path === "/documents") return [];
      if (path === "/ai/runs") return [];
      if (path === "/curricula/cur-1" && opts?.method === "PUT") {
        savedPayload = JSON.parse(String(opts.body));
        return {
          ...TWO_CHAPTERS,
          title: savedPayload.title,
          description: savedPayload.description,
          status: "draft",
          current_version_id: "ver-2",
          version_number: 2,
          chapters: savedPayload.chapters.map((ch: any, ci: number) => ({
            id: `ch-v2-${ci}`,
            position: ci + 1,
            title: ch.title,
            summary: ch.summary,
            topics: ch.topics.map((tp: any, ti: number) => ({
              id: `tp-v2-${ci}-${ti}`,
              position: ti + 1,
              ...tp,
            })),
          })),
        };
      }
      if (path === "/curricula/cur-1") return TWO_CHAPTERS;
      return [];
    });

    renderTeacher();
    fireEvent.click(await screen.findByRole("button", { name: /Inspect/i }));
    fireEvent.click(await screen.findByRole("button", { name: /Edit/i }));

    // Edit title & description
    fireEvent.change(screen.getByLabelText("Curriculum Title"), { target: { value: "Physics Honors Draft" } });
    fireEvent.change(screen.getByLabelText("Curriculum Description"), { target: { value: "Teacher-refined syllabus." } });

    // Edit outcome on Chapter 1 Topic 1
    fireEvent.change(screen.getByLabelText("Outcome 1.1.1"), { target: { value: "Derive average velocity" } });

    // Reorder Chapter 2 up (becomes Chapter 1) and reorder Topic 1.2 up
    fireEvent.click(screen.getByRole("button", { name: "Move chapter 2 up" }));
    fireEvent.click(screen.getByRole("button", { name: "Move topic 1.2 up" }));

    // Add a new chapter then delete it with confirmation
    fireEvent.click(screen.getByRole("button", { name: /Add Chapter/i }));
    expect(screen.getByText(/Chapters \(3\)/i)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Delete chapter 3" }));
    fireEvent.click(screen.getByRole("button", { name: "Confirm Delete" }));
    expect(screen.getByText(/Chapters \(2\)/i)).toBeInTheDocument();

    // Save Draft
    fireEvent.click(screen.getByRole("button", { name: /Save Draft/i }));

    expect(await screen.findByRole("status")).toHaveTextContent(/Saved draft v2\. Status remains draft\./i);
    expect(savedPayload.title).toBe("Physics Honors Draft");
    expect(savedPayload.description).toBe("Teacher-refined syllabus.");
    expect(savedPayload.chapters[0].title).toBe("Dynamics");
    expect(savedPayload.chapters[0].topics[0].title).toBe("Second Law");
    expect(savedPayload.chapters[1].topics[0].outcomes).toContain("Derive average velocity");
    expect(screen.getByRole("heading", { name: "Physics Honors Draft" })).toBeInTheDocument();
  });

  it("shows ErrorBanner when saving fails and keeps editor open", async () => {
    const mockReq = vi.mocked(api.apiRequest);
    mockReq.mockImplementation(async (path: string, opts?: RequestInit) => {
      if (path === "/subjects") return [{ id: "sub-1", name: "Physics", code: "PHY", description: null }];
      if (path === "/curricula") return [SAMPLE_CURRICULUM];
      if (path === "/assignments") return [];
      if (path === "/documents") return [];
      if (path === "/ai/runs") return [];
      if (path === "/curricula/cur-1" && opts?.method === "PUT") {
        throw new Error("Server rejected update");
      }
      if (path === "/curricula/cur-1") return SAMPLE_CURRICULUM;
      return [];
    });

    renderTeacher();
    fireEvent.click(await screen.findByRole("button", { name: /Inspect/i }));
    fireEvent.click(await screen.findByRole("button", { name: /Edit/i }));
    fireEvent.click(screen.getByRole("button", { name: /Save Draft/i }));

    expect((await screen.findAllByRole("alert"))[0]).toHaveTextContent(/Server rejected update/i);
    expect(screen.getByLabelText("Curriculum Title")).toBeInTheDocument();
  });

  it("uses dark theme styling on editor textarea and select", async () => {
    const mockReq = vi.mocked(api.apiRequest);
    mockReq.mockImplementation(async (path: string) => {
      if (path === "/subjects") return [{ id: "sub-1", name: "Physics", code: "PHY", description: null }];
      if (path === "/curricula") return [SAMPLE_CURRICULUM];
      if (path === "/assignments") return [];
      if (path === "/documents") return [];
      if (path === "/ai/runs") return [];
      if (path === "/curricula/cur-1") return SAMPLE_CURRICULUM;
      return [];
    });

    renderTeacher();
    fireEvent.click(await screen.findByRole("button", { name: /Inspect/i }));
    fireEvent.click(await screen.findByRole("button", { name: /Edit/i }));

    const desc = screen.getByLabelText("Curriculum Description");
    const diff = screen.getByLabelText("Difficulty");
    expect(desc.className).toContain("bg-black/25");
    expect(desc.className).not.toContain("bg-white");
    expect(diff.className).toContain("bg-black/25");
    expect(diff.className).not.toContain("bg-white");
  });

  it("closes editor on successful approval and hides Edit button, but keeps editor open on approval error", async () => {
    const mockReq = vi.mocked(api.apiRequest);
    let approved = false;
    let shouldFailReview = true;

    mockReq.mockImplementation(async (path: string, opts?: RequestInit) => {
      if (path === "/subjects") return [{ id: "sub-1", name: "Physics", code: "PHY", description: null }];
      if (path === "/curricula") return [{ ...SAMPLE_CURRICULUM, status: approved ? "approved" : "draft" }];
      if (path === "/assignments") return [];
      if (path === "/documents") return [];
      if (path === "/ai/runs") return [];
      if (path === "/curricula/cur-1/review" && opts?.method === "POST") {
        if (shouldFailReview) throw new Error("Review failed");
        approved = true;
        return { ...SAMPLE_CURRICULUM, status: "approved" };
      }
      if (path === "/curricula/cur-1") return { ...SAMPLE_CURRICULUM, status: approved ? "approved" : "draft" };
      return [];
    });

    renderTeacher();
    fireEvent.click(await screen.findByRole("button", { name: /Inspect/i }));
    fireEvent.click(await screen.findByRole("button", { name: /Edit/i }));
    expect(screen.getByLabelText("Curriculum Title")).toBeInTheDocument();

    // Failed approval keeps editor open
    fireEvent.click(screen.getByRole("button", { name: /Approve/i }));
    expect(await screen.findByRole("alert")).toHaveTextContent(/Review failed/i);
    expect(screen.getByLabelText("Curriculum Title")).toBeInTheDocument();

    // Successful approval closes editor and hides Edit button
    shouldFailReview = false;
    fireEvent.click(screen.getByRole("button", { name: /Approve/i }));
    await waitFor(() => {
      expect(screen.queryByLabelText("Curriculum Title")).not.toBeInTheDocument();
    });
    expect(screen.queryByRole("button", { name: /^Edit$/i })).not.toBeInTheDocument();
  });
});
