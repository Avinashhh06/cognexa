import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Check, Eye, FileUp, Pencil, Sparkles, X } from "lucide-react";
import { apiRequest } from "@/lib/api";
import { CurriculumEditor } from "@/components/teacher/CurriculumEditor";
import { Badge, Button, Card, CardContent, CardHeader, CardTitle, EmptyState, ErrorBanner, Input, Label, Skeleton } from "@/components/ui/primitives";
import type { AgentRun, Assignment, Curriculum, KnowledgeDocument, ModuleSummaryResponse, Subject } from "@/types/api";

export function TeacherDashboard() {
  const qc = useQueryClient();
  const [subjectName, setSubjectName] = useState("Computer Science");
  const [topicTitle, setTopicTitle] = useState("Data Structures & Algorithms");
  const [selectedTopicId, setSelectedTopicId] = useState<string>("");
  const [ragQuery, setRagQuery] = useState("");
  const [ragResult, setRagResult] = useState<string | null>(null);
  const [selectedCurriculumId, setSelectedCurriculumId] = useState<string | null>(null);
  const [isEditingCurriculum, setIsEditingCurriculum] = useState(false);
  const [saveNotice, setSaveNotice] = useState<string | null>(null);
  const [chapterSummaryStatus, setChapterSummaryStatus] = useState<Record<string, string>>({});
  const [err, setErr] = useState<string | null>(null);

  const { data: subjects = [] } = useQuery({ queryKey: ["subjects"], queryFn: () => apiRequest<Subject[]>("/subjects") });
  const { data: curricula = [] } = useQuery({ queryKey: ["curricula"], queryFn: () => apiRequest<Curriculum[]>("/curricula") });
  const {
    data: selectedCurriculum,
    isLoading: isCurriculumLoading,
    error: curriculumDetailError,
  } = useQuery({
    queryKey: ["curriculum", selectedCurriculumId],
    queryFn: () => apiRequest<Curriculum>(`/curricula/${selectedCurriculumId}`),
    enabled: Boolean(selectedCurriculumId),
  });
  const { data: assignments = [] } = useQuery({ queryKey: ["assignments"], queryFn: () => apiRequest<Assignment[]>("/assignments") });
  const { data: documents = [] } = useQuery({ queryKey: ["documents"], queryFn: () => apiRequest<KnowledgeDocument[]>("/documents") });
  const { data: runs = [] } = useQuery({ queryKey: ["agent-runs"], queryFn: () => apiRequest<AgentRun[]>("/ai/runs") });

  const genCurriculumMut = useMutation({
    mutationFn: async () => {
      let sid = subjects[0]?.id;
      if (!sid) {
        const s = await apiRequest<Subject>("/subjects", {
          method: "POST",
          body: JSON.stringify({ name: subjectName, code: subjectName.slice(0, 4).toUpperCase() + "101" }),
        });
        sid = s.id;
      }
      return apiRequest<Curriculum>("/ai/curricula/generate", {
        method: "POST",
        body: JSON.stringify({
          subject_id: sid,
          subject_name: subjectName,
          grade_level: "Grade 11",
          learning_objectives: ["Master core concepts and problem solving"],
        }),
      });
    },
    onSuccess: (created) => {
      setErr(null);
      setSaveNotice(null);
      setIsEditingCurriculum(false);
      setSelectedCurriculumId(created.id);
      qc.setQueryData(["curriculum", created.id], created);
      void qc.invalidateQueries({ queryKey: ["curricula"] });
      void qc.invalidateQueries({ queryKey: ["subjects"] });
      void qc.invalidateQueries({ queryKey: ["agent-runs"] });
    },
    onError: (e) => setErr(e instanceof Error ? e.message : "Failed to generate curriculum"),
  });

  const genAssignmentMut = useMutation({
    mutationFn: () =>
      apiRequest<Assignment>("/ai/assignments/generate", {
        method: "POST",
        body: JSON.stringify({
          topic_id: selectedTopicId || undefined,
          topic_title: topicTitle,
          grade_level: "Grade 11",
          difficulty: "intermediate",
          question_count: 3,
        }),
      }),
    onSuccess: () => {
      setErr(null);
      void qc.invalidateQueries({ queryKey: ["assignments"] });
      void qc.invalidateQueries({ queryKey: ["agent-runs"] });
    },
    onError: (e) => setErr(e instanceof Error ? e.message : "Failed to generate assignment"),
  });

  const reviewCurriculumMut = useMutation({
    mutationFn: ({ id, decision }: { id: string; decision: "approved" | "rejected" }) =>
      apiRequest<Curriculum>(`/curricula/${id}/review`, { method: "POST", body: JSON.stringify({ decision }) }),
    onSuccess: (updated) => {
      setErr(null);
      setIsEditingCurriculum(false);
      setSaveNotice(null);
      qc.setQueryData(["curriculum", updated.id], updated);
      void qc.invalidateQueries({ queryKey: ["curricula"] });
      void qc.invalidateQueries({ queryKey: ["curriculum", updated.id] });
    },
    onError: (e) => setErr(e instanceof Error ? e.message : "Failed to review curriculum"),
  });

  const reviewAssignmentMut = useMutation({
    mutationFn: ({ id, decision }: { id: string; decision: "approved" | "rejected" }) =>
      apiRequest(`/assignments/${id}/review`, { method: "POST", body: JSON.stringify({ decision }) }),
    onSuccess: () => void qc.invalidateQueries({ queryKey: ["assignments"] }),
  });

  const summarizeChapterMut = useMutation({
    mutationFn: ({ curriculumId, chapterId, force }: { curriculumId: string; chapterId: string; force: boolean }) =>
      apiRequest<ModuleSummaryResponse>(`/curricula/${curriculumId}/chapters/${chapterId}/summarize`, {
        method: "POST",
        body: JSON.stringify({ force }),
      }),
    onSuccess: (res, vars) => {
      if (res.status === "success" && res.summary) {
        setChapterSummaryStatus((prev) => {
          const next = { ...prev };
          delete next[vars.chapterId];
          return next;
        });
        qc.setQueryData<Curriculum | undefined>(["curriculum", vars.curriculumId], (prev) =>
          prev
            ? {
                ...prev,
                chapters: (prev.chapters || []).map((c) =>
                  c.id === vars.chapterId ? { ...c, summary: res.summary } : c
                ),
              }
            : prev
        );
        void qc.invalidateQueries({ queryKey: ["curricula"] });
      } else {
        setChapterSummaryStatus((prev) => ({
          ...prev,
          [vars.chapterId]:
            res.reason ||
            (res.status === "insufficient_context"
              ? "Not enough module content or PDF context to generate a reliable summary."
              : "Failed to generate module summary."),
        }));
      }
    },
    onError: (e, vars) => {
      setChapterSummaryStatus((prev) => ({
        ...prev,
        [vars.chapterId]: e instanceof Error ? e.message : "Failed to generate module summary.",
      }));
    },
  });

  const uploadMut = useMutation({
    mutationFn: async (file: File) => {
      const fd = new FormData();
      fd.append("file", file);
      fd.append("title", file.name);
      fd.append("doc_type", "notes");
      fd.append("auto_ingest", "true");
      return apiRequest<KnowledgeDocument>("/documents", { method: "POST", body: fd });
    },
    onSuccess: () => void qc.invalidateQueries({ queryKey: ["documents"] }),
    onError: (e) => setErr(e instanceof Error ? e.message : "Upload failed"),
  });

  const ragSearchMut = useMutation({
    mutationFn: (q: string) =>
      apiRequest<{ sufficient_evidence: boolean; passages: Array<{ text: string }> }>("/documents/rag/query", {
        method: "POST",
        body: JSON.stringify({ query: q, top_k: 3 }),
      }),
    onSuccess: (res) => {
      setRagResult(res.sufficient_evidence && res.passages[0] ? res.passages[0].text : "No sufficient evidence found.");
    },
  });

  return (
    <div className="space-y-6">
      {err && <ErrorBanner message={err} />}

      {/* AI Generation Studio */}
      <div className="grid gap-6 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>AI Curriculum Generator</CardTitle>
            <Badge tone="blue">Human-in-the-Loop Draft</Badge>
          </CardHeader>
          <CardContent className="space-y-3">
            <div>
              <Label htmlFor="subj">Subject Name</Label>
              <Input id="subj" value={subjectName} onChange={(e) => setSubjectName(e.target.value)} />
            </div>
            <Button onClick={() => genCurriculumMut.mutate()} disabled={genCurriculumMut.isPending}>
              <Sparkles className="h-4 w-4" />
              {genCurriculumMut.isPending ? "Generating Draft..." : "Generate Draft Curriculum"}
            </Button>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>AI Assignment Generator</CardTitle>
            <Badge tone="blue">Teacher Approval Required</Badge>
          </CardHeader>
          <CardContent className="space-y-3">
            {curricula.some((c) => (c.chapters ?? []).some((ch) => ch.topics.length > 0)) && (
              <div>
                <Label htmlFor="asgn-topic-select">Link to Curriculum Topic (optional)</Label>
                <select
                  id="asgn-topic-select"
                  className="h-10 w-full rounded-lg border border-slate-300 bg-black/25 px-3 text-sm text-slate-900 transition hover:border-slate-400 focus:border-brand-500 focus:bg-black/40 focus:outline-none focus:ring-2 focus:ring-brand-500/30"
                  value={selectedTopicId}
                  onChange={(e) => {
                    const tid = e.target.value;
                    setSelectedTopicId(tid);
                    if (tid) {
                      for (const c of curricula) {
                        for (const ch of c.chapters ?? []) {
                          const found = ch.topics.find((t) => t.id === tid);
                          if (found) {
                            setTopicTitle(found.title);
                            return;
                          }
                        }
                      }
                    }
                  }}
                >
                  <option className="bg-[#0e1129] text-slate-900" value="">None (unlinked)</option>
                  {curricula.flatMap((c) =>
                    (c.chapters ?? []).flatMap((ch) =>
                      ch.topics.map((t) => (
                        <option className="bg-[#0e1129] text-slate-900" key={t.id} value={t.id}>
                          {c.title} — {t.title}
                        </option>
                      ))
                    )
                  )}
                </select>
              </div>
            )}
            <div>
              <Label htmlFor="topic">Topic Title</Label>
              <Input id="topic" value={topicTitle} onChange={(e) => setTopicTitle(e.target.value)} />
            </div>
            <Button onClick={() => genAssignmentMut.mutate()} disabled={genAssignmentMut.isPending}>
              <Sparkles className="h-4 w-4" />
              {genAssignmentMut.isPending ? "Generating Draft..." : "Generate Draft Assignment"}
            </Button>
          </CardContent>
        </Card>
      </div>

      {/* Review & Approval Queues */}
      <div className="grid gap-6 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>Curricula ({curricula.length})</CardTitle>
          </CardHeader>
          <CardContent>
            {curricula.length === 0 ? (
              <EmptyState title="No curricula yet" description="Generate or create a curriculum to review and publish." />
            ) : (
              <div className="space-y-2.5">
                {curricula.map((c) => (
                  <div
                    key={c.id}
                    className={`flex items-center justify-between rounded-lg border p-3 ${
                      selectedCurriculumId === c.id ? "border-brand-500 bg-brand-50/40" : "border-slate-200"
                    }`}
                  >
                    <div>
                      <button
                        type="button"
                        onClick={() => {
                          setSelectedCurriculumId(c.id);
                          setIsEditingCurriculum(false);
                          setSaveNotice(null);
                        }}
                        className="text-left text-sm font-semibold text-slate-900 hover:underline"
                      >
                        {c.title}
                      </button>
                      <div className="mt-1 flex items-center gap-1.5">
                        <Badge tone={c.status === "approved" ? "emerald" : c.status === "draft" ? "amber" : "slate"}>{c.status}</Badge>
                        {c.version_number != null && <Badge tone="slate">v{c.version_number}</Badge>}
                      </div>
                    </div>
                    <div className="flex gap-1.5">
                      <Button
                        size="sm"
                        variant="outline"
                        onClick={() => {
                          setSelectedCurriculumId(c.id);
                          setIsEditingCurriculum(false);
                          setSaveNotice(null);
                        }}
                      >
                        <Eye className="h-3.5 w-3.5" /> Inspect
                      </Button>
                      {c.status === "draft" && (
                        <>
                          <Button size="sm" onClick={() => reviewCurriculumMut.mutate({ id: c.id, decision: "approved" })}>
                            <Check className="h-3.5 w-3.5" /> Approve
                          </Button>
                          <Button size="sm" variant="outline" onClick={() => reviewCurriculumMut.mutate({ id: c.id, decision: "rejected" })}>
                            <X className="h-3.5 w-3.5" />
                          </Button>
                        </>
                      )}
                    </div>
                  </div>
                ))}
              </div>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Assignments ({assignments.length})</CardTitle>
          </CardHeader>
          <CardContent>
            {assignments.length === 0 ? (
              <EmptyState title="No assignments yet" description="Generate an assignment draft above to review and publish." />
            ) : (
              <div className="space-y-2.5">
                {assignments.map((a) => (
                  <div key={a.id} className="flex items-center justify-between rounded-lg border border-slate-200 p-3">
                    <div>
                      <p className="text-sm font-semibold text-slate-900">{a.title}</p>
                      <Badge tone={a.status === "published" ? "emerald" : a.status === "draft" ? "amber" : "slate"}>{a.status}</Badge>
                    </div>
                    {a.status === "draft" && (
                      <div className="flex gap-1.5">
                        <Button size="sm" onClick={() => reviewAssignmentMut.mutate({ id: a.id, decision: "approved" })}>
                          <Check className="h-3.5 w-3.5" /> Publish
                        </Button>
                        <Button size="sm" variant="outline" onClick={() => reviewAssignmentMut.mutate({ id: a.id, decision: "rejected" })}>
                          <X className="h-3.5 w-3.5" />
                        </Button>
                      </div>
                    )}
                  </div>
                ))}
              </div>
            )}
          </CardContent>
        </Card>
      </div>

      {/* Curriculum Draft Detail / Preview */}
      {selectedCurriculumId && (
        <Card>
          <CardHeader>
            <div>
              <CardTitle>Curriculum Draft Preview</CardTitle>
              {selectedCurriculum && (
                <div className="mt-1 flex items-center gap-2">
                  <Badge tone={selectedCurriculum.status === "approved" ? "emerald" : selectedCurriculum.status === "draft" ? "amber" : "slate"}>
                    {selectedCurriculum.status}
                  </Badge>
                  {selectedCurriculum.version_number != null && <Badge tone="blue">v{selectedCurriculum.version_number}</Badge>}
                </div>
              )}
            </div>
            <div className="flex items-center gap-2">
              {selectedCurriculum && selectedCurriculum.status === "draft" && !isEditingCurriculum && (
                <Button size="sm" variant="outline" onClick={() => { setIsEditingCurriculum(true); setSaveNotice(null); }}>
                  <Pencil className="h-3.5 w-3.5" /> Edit
                </Button>
              )}
              <Button size="sm" variant="ghost" onClick={() => { setSelectedCurriculumId(null); setIsEditingCurriculum(false); setSaveNotice(null); }}>
                Close
              </Button>
            </div>
          </CardHeader>
          <CardContent className="space-y-4">
            {saveNotice && (
              <div role="status" className="rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-2.5 text-sm text-emerald-800">
                {saveNotice}
              </div>
            )}
            {isCurriculumLoading ? (
              <Skeleton className="h-32 w-full" />
            ) : curriculumDetailError ? (
              <ErrorBanner message={(curriculumDetailError as Error)?.message || "Failed to load curriculum details."} />
            ) : !selectedCurriculum ? (
              <EmptyState title="Curriculum unavailable" description="Select a curriculum to inspect its chapters and topics." />
            ) : isEditingCurriculum ? (
              <CurriculumEditor
                key={`${selectedCurriculum.id}-${selectedCurriculum.current_version_id ?? ""}`}
                curriculum={selectedCurriculum}
                onCancel={() => setIsEditingCurriculum(false)}
                onSaved={(updated) => {
                  qc.setQueryData(["curriculum", updated.id], updated);
                  void qc.invalidateQueries({ queryKey: ["curricula"] });
                  setSaveNotice(`Saved draft v${updated.version_number ?? ""}. Status remains ${updated.status}.`);
                  setIsEditingCurriculum(false);
                }}
              />
            ) : (
              <>
                <div>
                  <h3 className="text-base font-semibold text-slate-900">{selectedCurriculum.title}</h3>
                  {selectedCurriculum.description && (
                    <p className="mt-1 text-sm text-slate-600">{selectedCurriculum.description}</p>
                  )}
                </div>

                {!selectedCurriculum.chapters || selectedCurriculum.chapters.length === 0 ? (
                  <EmptyState title="No chapters in this curriculum" description="This curriculum version has no chapters yet." />
                ) : (
                  <div className="space-y-4">
                    {selectedCurriculum.chapters.map((ch) => (
                      <div key={ch.id} className="rounded-lg border border-slate-200 p-4 space-y-3">
                        <div className="flex flex-wrap items-start justify-between gap-2">
                          <div className="flex-1">
                            <h4 className="text-sm font-semibold text-slate-900">
                              Chapter {ch.position}: {ch.title}
                            </h4>
                            {ch.summary ? (
                              <p className="mt-1 text-xs text-slate-600">{ch.summary}</p>
                            ) : (
                              <p className="mt-1 text-xs italic text-slate-400">No module summary yet.</p>
                            )}
                          </div>
                          <Button
                            size="sm"
                            variant="outline"
                            disabled={
                              summarizeChapterMut.isPending &&
                              summarizeChapterMut.variables?.chapterId === ch.id
                            }
                            onClick={() =>
                              summarizeChapterMut.mutate({
                                curriculumId: selectedCurriculum.id,
                                chapterId: ch.id,
                                force: Boolean(ch.summary),
                              })
                            }
                          >
                            {summarizeChapterMut.isPending &&
                            summarizeChapterMut.variables?.chapterId === ch.id
                              ? "Summarizing..."
                              : ch.summary
                                ? "Regenerate Summary"
                                : "Generate Summary"}
                          </Button>
                        </div>
                        {chapterSummaryStatus[ch.id] && (
                          <p className="rounded-md border border-amber-500/30 bg-amber-500/10 px-2.5 py-1.5 text-xs text-amber-200">
                            {chapterSummaryStatus[ch.id]}
                          </p>
                        )}
                        {ch.topics.length === 0 ? (
                          <p className="text-xs text-slate-500">No topics in this chapter.</p>
                        ) : (
                          <div className="space-y-2">
                            {ch.topics.map((t) => (
                              <div key={t.id} className="rounded-md border border-slate-100 bg-slate-50/60 p-3">
                                <div className="flex flex-wrap items-center justify-between gap-2">
                                  <span className="text-sm font-medium text-slate-900">{t.title}</span>
                                  <div className="flex items-center gap-1.5">
                                    {t.estimated_minutes != null && <Badge tone="slate">{t.estimated_minutes} min</Badge>}
                                    <Badge tone="blue">{t.difficulty}</Badge>
                                  </div>
                                </div>
                                {t.description && <p className="mt-1 text-xs text-slate-600">{t.description}</p>}
                                {t.outcomes && t.outcomes.length > 0 && (
                                  <ul className="mt-2 list-disc space-y-0.5 pl-4 text-xs text-slate-600">
                                    {t.outcomes.map((o, idx) => (
                                      <li key={idx}>{o}</li>
                                    ))}
                                  </ul>
                                )}
                              </div>
                            ))}
                          </div>
                        )}
                      </div>
                    ))}
                  </div>
                )}
              </>
            )}
          </CardContent>
        </Card>
      )}

      {/* Knowledge Base & RAG */}
      <Card>
        <CardHeader>
          <CardTitle>Knowledge Documents & RAG Ingestion</CardTitle>
          <label className="inline-flex cursor-pointer items-center gap-2 rounded-lg bg-brand-600 px-3 py-1.5 text-xs font-medium text-white transition hover:-translate-y-0.5 hover:brightness-110">
            <FileUp className="h-3.5 w-3.5" />
            Upload Document
            <input
              type="file"
              className="hidden"
              onChange={(e) => {
                const f = e.target.files?.[0];
                if (f) uploadMut.mutate(f);
              }}
            />
          </label>
        </CardHeader>
        <CardContent className="space-y-4">
          <div className="flex gap-2">
            <Input placeholder="Test RAG retrieval across uploaded documents..." value={ragQuery} onChange={(e) => setRagQuery(e.target.value)} />
            <Button variant="outline" onClick={() => ragQuery && ragSearchMut.mutate(ragQuery)}>Search</Button>
          </div>
          {ragResult && <div className="rounded-lg bg-slate-50 p-3 text-xs text-slate-700">{ragResult}</div>}

          {documents.length === 0 ? (
            <EmptyState title="No documents uploaded" description="Upload PDF, DOCX, PPTX, TXT, MD, HTML, CSV, or XLSX course materials." />
          ) : (
            <div className="space-y-2">
              {documents.map((d) => (
                <div key={d.id} className="flex items-center justify-between rounded-lg border border-slate-200 px-3 py-2 text-sm">
                  <span className="font-medium text-slate-800">{d.title}</span>
                  <Badge tone={d.status === "indexed" ? "emerald" : d.status === "failed" ? "rose" : "amber"}>{d.status}</Badge>
                </div>
              ))}
            </div>
          )}
        </CardContent>
      </Card>

      {/* AI Generation History */}
      <Card>
        <CardHeader>
          <CardTitle>Recent AI Agent Runs ({runs.length})</CardTitle>
        </CardHeader>
        <CardContent>
          {runs.length === 0 ? (
            <EmptyState title="No agent runs recorded" description="Agent executions will appear here with model and token metrics." />
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead>
                  <tr className="border-b border-slate-200 text-slate-500">
                    <th className="py-2">Agent</th>
                    <th className="py-2">Status</th>
                    <th className="py-2">Model</th>
                    <th className="py-2">Tokens (P/C)</th>
                  </tr>
                </thead>
                <tbody>
                  {runs.slice(0, 10).map((r) => (
                    <tr key={r.id} className="border-b border-slate-100">
                      <td className="py-2 font-medium text-slate-900">{r.agent_name}</td>
                      <td className="py-2"><Badge tone={r.status === "succeeded" ? "emerald" : "rose"}>{r.status}</Badge></td>
                      <td className="py-2 text-slate-600">{r.model || "—"}</td>
                      <td className="py-2 text-slate-600">{r.prompt_tokens} / {r.completion_tokens}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
