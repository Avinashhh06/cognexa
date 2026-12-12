import React, { useState } from "react";
import { useMutation } from "@tanstack/react-query";
import { ArrowDown, ArrowUp, ChevronDown, ChevronRight, Plus, Save, Trash2 } from "lucide-react";
import { apiRequest } from "@/lib/api";
import { Badge, Button, ErrorBanner, Input, Label } from "@/components/ui/primitives";
import type { Curriculum } from "@/types/api";

type Difficulty = "beginner" | "intermediate" | "advanced";

interface DraftTopic {
  localKey: string;
  id?: string;
  title: string;
  description: string;
  difficulty: Difficulty;
  estimated_minutes: string;
  outcomes: string[];
  collapsed?: boolean;
}

interface DraftChapter {
  localKey: string;
  id?: string;
  title: string;
  summary: string;
  topics: DraftTopic[];
  collapsed?: boolean;
}

interface DraftState {
  title: string;
  description: string;
  change_note: string;
  chapters: DraftChapter[];
}

function makeKey(prefix: string): string {
  return `${prefix}-${Math.random().toString(36).slice(2, 9)}`;
}

function toDifficulty(v: string | undefined): Difficulty {
  return v === "beginner" || v === "advanced" ? v : "intermediate";
}

function cloneToDraft(c: Curriculum): DraftState {
  return {
    title: c.title,
    description: c.description ?? "",
    change_note: "",
    chapters: (c.chapters ?? []).map((ch) => ({
      localKey: ch.id || makeKey("ch"),
      id: ch.id,
      title: ch.title,
      summary: ch.summary ?? "",
      collapsed: false,
      topics: (ch.topics ?? []).map((t) => ({
        localKey: t.id || makeKey("tp"),
        id: t.id,
        title: t.title,
        description: t.description ?? "",
        difficulty: toDifficulty(t.difficulty),
        estimated_minutes: t.estimated_minutes != null ? String(t.estimated_minutes) : "",
        outcomes: [...(t.outcomes ?? [])],
        collapsed: false,
      })),
    })),
  };
}

function moveItem<T>(arr: T[], index: number, delta: -1 | 1): T[] {
  const target = index + delta;
  if (target < 0 || target >= arr.length) return arr;
  const copy = [...arr];
  const [item] = copy.splice(index, 1);
  copy.splice(target, 0, item);
  return copy;
}

function validateDraft(draft: DraftState): string | null {
  if (!draft.title.trim()) return "Curriculum title is required.";
  if (draft.title.trim().length > 250) return "Curriculum title must be 250 characters or fewer.";
  if (draft.chapters.length === 0) return "Curriculum must contain at least one chapter.";
  for (let ci = 0; ci < draft.chapters.length; ci++) {
    const ch = draft.chapters[ci];
    if (!ch.title.trim()) return `Chapter ${ci + 1} title is required.`;
    if (ch.topics.length === 0) return `Chapter ${ci + 1} ("${ch.title.trim()}") must contain at least one topic.`;
    for (let ti = 0; ti < ch.topics.length; ti++) {
      const tp = ch.topics[ti];
      if (!tp.title.trim()) return `Topic ${ti + 1} in Chapter ${ci + 1} requires a title.`;
      if (tp.estimated_minutes.trim() !== "") {
        const mins = Number(tp.estimated_minutes);
        if (!Number.isInteger(mins) || mins < 1 || mins > 10000) {
          return `Estimated minutes for "${tp.title.trim()}" must be an integer between 1 and 10000.`;
        }
      }
    }
  }
  return null;
}

export function CurriculumEditor({
  curriculum,
  onCancel,
  onSaved,
}: {
  curriculum: Curriculum;
  onCancel: () => void;
  onSaved: (updated: Curriculum) => void;
}) {
  const [draft, setDraft] = useState<DraftState>(() => cloneToDraft(curriculum));
  const [validationErr, setValidationErr] = useState<string | null>(null);
  const [confirmDeleteKey, setConfirmDeleteKey] = useState<string | null>(null);

  const saveMut = useMutation({
    mutationFn: (payload: {
      title: string;
      description: string | null;
      change_note: string | null;
      chapters: Array<{
        title: string;
        summary: string | null;
        topics: Array<{
          title: string;
          description: string | null;
          estimated_minutes: number | null;
          difficulty: Difficulty;
          outcomes: string[];
        }>;
      }>;
    }) =>
      apiRequest<Curriculum>(`/curricula/${curriculum.id}`, {
        method: "PUT",
        body: JSON.stringify(payload),
      }),
    onSuccess: (updated) => {
      setValidationErr(null);
      onSaved(updated);
    },
  });

  const handleSave = (e: React.FormEvent) => {
    e.preventDefault();
    const err = validateDraft(draft);
    if (err) {
      setValidationErr(err);
      return;
    }
    setValidationErr(null);
    saveMut.mutate({
      title: draft.title.trim(),
      description: draft.description.trim() || null,
      change_note: draft.change_note.trim() || null,
      chapters: draft.chapters.map((ch) => ({
        title: ch.title.trim(),
        summary: ch.summary.trim() || null,
        topics: ch.topics.map((tp) => ({
          title: tp.title.trim(),
          description: tp.description.trim() || null,
          estimated_minutes: tp.estimated_minutes.trim() ? Number(tp.estimated_minutes) : null,
          difficulty: tp.difficulty,
          outcomes: tp.outcomes.map((o) => o.trim()).filter(Boolean),
        })),
      })),
    });
  };

  const updateChapter = (cIdx: number, patch: Partial<DraftChapter>) => {
    setDraft((prev) => ({
      ...prev,
      chapters: prev.chapters.map((ch, i) => (i === cIdx ? { ...ch, ...patch } : ch)),
    }));
  };

  const updateTopic = (cIdx: number, tIdx: number, patch: Partial<DraftTopic>) => {
    setDraft((prev) => ({
      ...prev,
      chapters: prev.chapters.map((ch, i) =>
        i === cIdx
          ? { ...ch, topics: ch.topics.map((tp, j) => (j === tIdx ? { ...tp, ...patch } : tp)) }
          : ch
      ),
    }));
  };

  const addChapter = () => {
    setDraft((prev) => ({
      ...prev,
      chapters: [
        ...prev.chapters,
        {
          localKey: makeKey("ch"),
          title: `New Chapter ${prev.chapters.length + 1}`,
          summary: "",
          collapsed: false,
          topics: [
            {
              localKey: makeKey("tp"),
              title: "New Topic 1",
              description: "",
              difficulty: "intermediate",
              estimated_minutes: "30",
              outcomes: ["Explain key concepts"],
              collapsed: false,
            },
          ],
        },
      ],
    }));
  };

  const removeChapter = (cIdx: number) => {
    setConfirmDeleteKey(null);
    setDraft((prev) => ({
      ...prev,
      chapters: prev.chapters.filter((_, i) => i !== cIdx),
    }));
  };

  const addTopic = (cIdx: number) => {
    setDraft((prev) => ({
      ...prev,
      chapters: prev.chapters.map((ch, i) =>
        i === cIdx
          ? {
              ...ch,
              collapsed: false,
              topics: [
                ...ch.topics,
                {
                  localKey: makeKey("tp"),
                  title: `New Topic ${ch.topics.length + 1}`,
                  description: "",
                  difficulty: "intermediate",
                  estimated_minutes: "30",
                  outcomes: [],
                  collapsed: false,
                },
              ],
            }
          : ch
      ),
    }));
  };

  const removeTopic = (cIdx: number, tIdx: number) => {
    setConfirmDeleteKey(null);
    setDraft((prev) => ({
      ...prev,
      chapters: prev.chapters.map((ch, i) =>
        i === cIdx ? { ...ch, topics: ch.topics.filter((_, j) => j !== tIdx) } : ch
      ),
    }));
  };

  const errorMessage = validationErr || (saveMut.isError ? (saveMut.error as Error)?.message || "Failed to save curriculum draft." : null);

  return (
    <form noValidate onSubmit={handleSave} className="space-y-5">
      {errorMessage && <ErrorBanner message={errorMessage} />}

      <div className="grid gap-4 md:grid-cols-2">
        <div>
          <Label htmlFor="cur-title">Curriculum Title</Label>
          <Input
            id="cur-title"
            value={draft.title}
            maxLength={250}
            onChange={(e) => setDraft((p) => ({ ...p, title: e.target.value }))}
          />
        </div>
        <div>
          <Label htmlFor="cur-note">Version Change Note (optional)</Label>
          <Input
            id="cur-note"
            placeholder="e.g. Refined learning outcomes and added Chapter 2"
            value={draft.change_note}
            maxLength={500}
            onChange={(e) => setDraft((p) => ({ ...p, change_note: e.target.value }))}
          />
        </div>
      </div>

      <div>
        <Label htmlFor="cur-desc">Curriculum Description</Label>
        <textarea
          id="cur-desc"
          rows={2}
          className="w-full rounded-lg border border-slate-300 bg-black/25 px-3 py-2.5 text-sm text-slate-900 transition placeholder:text-slate-400 hover:border-slate-400 focus:border-brand-500 focus:bg-black/40 focus:outline-none focus:ring-2 focus:ring-brand-500/30 disabled:cursor-not-allowed disabled:opacity-50"
          value={draft.description}
          disabled={saveMut.isPending}
          onChange={(e) => setDraft((p) => ({ ...p, description: e.target.value }))}
        />
      </div>

      <div className="flex flex-wrap items-center justify-between gap-2">
        <h4 className="text-sm font-semibold text-slate-900">Chapters ({draft.chapters.length})</h4>
        <Button type="button" size="sm" variant="outline" onClick={addChapter}>
          <Plus className="h-3.5 w-3.5" /> Add Chapter
        </Button>
      </div>

      <div className="space-y-4">
        {draft.chapters.map((ch, cIdx) => (
          <div key={ch.localKey} className="rounded-lg border border-slate-200 p-4 space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <button
                type="button"
                onClick={() => updateChapter(cIdx, { collapsed: !ch.collapsed })}
                className="inline-flex items-center gap-1.5 text-sm font-semibold text-slate-900"
              >
                {ch.collapsed ? <ChevronRight className="h-4 w-4" /> : <ChevronDown className="h-4 w-4" />}
                Chapter {cIdx + 1}
                <Badge tone="slate">{ch.topics.length} topics</Badge>
              </button>

              <div className="flex flex-wrap items-center gap-1.5">
                <Button
                  type="button"
                  size="sm"
                  variant="ghost"
                  aria-label={`Move chapter ${cIdx + 1} up`}
                  disabled={cIdx === 0}
                  onClick={() => setDraft((p) => ({ ...p, chapters: moveItem(p.chapters, cIdx, -1) }))}
                >
                  <ArrowUp className="h-3.5 w-3.5" />
                </Button>
                <Button
                  type="button"
                  size="sm"
                  variant="ghost"
                  aria-label={`Move chapter ${cIdx + 1} down`}
                  disabled={cIdx === draft.chapters.length - 1}
                  onClick={() => setDraft((p) => ({ ...p, chapters: moveItem(p.chapters, cIdx, 1) }))}
                >
                  <ArrowDown className="h-3.5 w-3.5" />
                </Button>
                {confirmDeleteKey === ch.localKey ? (
                  <>
                    <Button type="button" size="sm" variant="danger" onClick={() => removeChapter(cIdx)}>
                      Confirm Delete
                    </Button>
                    <Button type="button" size="sm" variant="ghost" onClick={() => setConfirmDeleteKey(null)}>
                      Cancel
                    </Button>
                  </>
                ) : (
                  <Button
                    type="button"
                    size="sm"
                    variant="outline"
                    aria-label={`Delete chapter ${cIdx + 1}`}
                    onClick={() => setConfirmDeleteKey(ch.localKey)}
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </Button>
                )}
              </div>
            </div>

            {!ch.collapsed && (
              <div className="space-y-3">
                <div className="grid gap-3 md:grid-cols-2">
                  <div>
                    <Label htmlFor={`ch-title-${ch.localKey}`}>Chapter {cIdx + 1} Title</Label>
                    <Input
                      id={`ch-title-${ch.localKey}`}
                      value={ch.title}
                      maxLength={250}
                      onChange={(e) => updateChapter(cIdx, { title: e.target.value })}
                    />
                  </div>
                  <div>
                    <Label htmlFor={`ch-sum-${ch.localKey}`}>Chapter {cIdx + 1} Summary</Label>
                    <Input
                      id={`ch-sum-${ch.localKey}`}
                      value={ch.summary}
                      onChange={(e) => updateChapter(cIdx, { summary: e.target.value })}
                    />
                  </div>
                </div>

                <div className="flex items-center justify-between pt-1">
                  <span className="text-xs font-medium text-slate-600">Topics ({ch.topics.length})</span>
                  <Button type="button" size="sm" variant="outline" onClick={() => addTopic(cIdx)}>
                    <Plus className="h-3.5 w-3.5" /> Add Topic
                  </Button>
                </div>

                <div className="space-y-3">
                  {ch.topics.map((tp, tIdx) => (
                    <div key={tp.localKey} className="rounded-md border border-slate-200 bg-slate-50/50 p-3 space-y-3">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <button
                          type="button"
                          onClick={() => updateTopic(cIdx, tIdx, { collapsed: !tp.collapsed })}
                          className="inline-flex items-center gap-1 text-xs font-semibold text-slate-800"
                        >
                          {tp.collapsed ? <ChevronRight className="h-3.5 w-3.5" /> : <ChevronDown className="h-3.5 w-3.5" />}
                          Topic {cIdx + 1}.{tIdx + 1}
                        </button>
                        <div className="flex items-center gap-1">
                          <Button
                            type="button"
                            size="sm"
                            variant="ghost"
                            aria-label={`Move topic ${cIdx + 1}.${tIdx + 1} up`}
                            disabled={tIdx === 0}
                            onClick={() => updateChapter(cIdx, { topics: moveItem(ch.topics, tIdx, -1) })}
                          >
                            <ArrowUp className="h-3.5 w-3.5" />
                          </Button>
                          <Button
                            type="button"
                            size="sm"
                            variant="ghost"
                            aria-label={`Move topic ${cIdx + 1}.${tIdx + 1} down`}
                            disabled={tIdx === ch.topics.length - 1}
                            onClick={() => updateChapter(cIdx, { topics: moveItem(ch.topics, tIdx, 1) })}
                          >
                            <ArrowDown className="h-3.5 w-3.5" />
                          </Button>
                          {confirmDeleteKey === tp.localKey ? (
                            <>
                              <Button type="button" size="sm" variant="danger" onClick={() => removeTopic(cIdx, tIdx)}>
                                Confirm
                              </Button>
                              <Button type="button" size="sm" variant="ghost" onClick={() => setConfirmDeleteKey(null)}>
                                Cancel
                              </Button>
                            </>
                          ) : (
                            <Button
                              type="button"
                              size="sm"
                              variant="outline"
                              aria-label={`Delete topic ${cIdx + 1}.${tIdx + 1}`}
                              onClick={() => setConfirmDeleteKey(tp.localKey)}
                            >
                              <Trash2 className="h-3.5 w-3.5" />
                            </Button>
                          )}
                        </div>
                      </div>

                      {!tp.collapsed && (
                        <div className="space-y-3">
                          <div className="grid gap-3 md:grid-cols-3">
                            <div className="md:col-span-1">
                              <Label htmlFor={`tp-title-${tp.localKey}`}>Topic Title</Label>
                              <Input
                                id={`tp-title-${tp.localKey}`}
                                value={tp.title}
                                maxLength={250}
                                onChange={(e) => updateTopic(cIdx, tIdx, { title: e.target.value })}
                              />
                            </div>
                            <div>
                              <Label htmlFor={`tp-diff-${tp.localKey}`}>Difficulty</Label>
                              <select
                                id={`tp-diff-${tp.localKey}`}
                                className="h-10 w-full rounded-lg border border-slate-300 bg-black/25 px-3 text-sm text-slate-900 transition hover:border-slate-400 focus:border-brand-500 focus:bg-black/40 focus:outline-none focus:ring-2 focus:ring-brand-500/30 disabled:cursor-not-allowed disabled:opacity-50"
                                value={tp.difficulty}
                                disabled={saveMut.isPending}
                                onChange={(e) => updateTopic(cIdx, tIdx, { difficulty: toDifficulty(e.target.value) })}
                              >
                                <option className="bg-[#0e1129] text-slate-900" value="beginner">beginner</option>
                                <option className="bg-[#0e1129] text-slate-900" value="intermediate">intermediate</option>
                                <option className="bg-[#0e1129] text-slate-900" value="advanced">advanced</option>
                              </select>
                            </div>
                            <div>
                              <Label htmlFor={`tp-min-${tp.localKey}`}>Estimated Minutes</Label>
                              <Input
                                id={`tp-min-${tp.localKey}`}
                                type="number"
                                min={1}
                                max={10000}
                                value={tp.estimated_minutes}
                                onChange={(e) => updateTopic(cIdx, tIdx, { estimated_minutes: e.target.value })}
                              />
                            </div>
                          </div>

                          <div>
                            <Label htmlFor={`tp-desc-${tp.localKey}`}>Topic Description</Label>
                            <Input
                              id={`tp-desc-${tp.localKey}`}
                              value={tp.description}
                              onChange={(e) => updateTopic(cIdx, tIdx, { description: e.target.value })}
                            />
                          </div>

                          <div className="space-y-2">
                            <div className="flex items-center justify-between">
                              <span className="text-xs font-medium text-slate-600">Learning Outcomes ({tp.outcomes.length})</span>
                              <Button
                                type="button"
                                size="sm"
                                variant="ghost"
                                onClick={() => updateTopic(cIdx, tIdx, { outcomes: [...tp.outcomes, ""] })}
                              >
                                <Plus className="h-3 w-3" /> Add Outcome
                              </Button>
                            </div>
                            {tp.outcomes.map((out, oIdx) => (
                              <div key={oIdx} className="flex items-center gap-2">
                                <Input
                                  aria-label={`Outcome ${cIdx + 1}.${tIdx + 1}.${oIdx + 1}`}
                                  value={out}
                                  placeholder="Learning outcome..."
                                  onChange={(e) => {
                                    const next = [...tp.outcomes];
                                    next[oIdx] = e.target.value;
                                    updateTopic(cIdx, tIdx, { outcomes: next });
                                  }}
                                />
                                <Button
                                  type="button"
                                  size="sm"
                                  variant="ghost"
                                  aria-label={`Delete outcome ${cIdx + 1}.${tIdx + 1}.${oIdx + 1}`}
                                  onClick={() => {
                                    updateTopic(cIdx, tIdx, {
                                      outcomes: tp.outcomes.filter((_, idx) => idx !== oIdx),
                                    });
                                  }}
                                >
                                  <Trash2 className="h-3.5 w-3.5" />
                                </Button>
                              </div>
                            ))}
                          </div>
                        </div>
                      )}
                    </div>
                  ))}
                </div>
              </div>
            )}
          </div>
        ))}
      </div>

      {errorMessage && <ErrorBanner message={errorMessage} />}

      <div className="flex flex-wrap items-center justify-end gap-2 border-t border-slate-200 pt-4">
        <Button type="button" variant="outline" onClick={onCancel} disabled={saveMut.isPending}>
          Cancel
        </Button>
        <Button type="submit" disabled={saveMut.isPending}>
          <Save className="h-4 w-4" />
          {saveMut.isPending ? "Saving Draft..." : "Save Draft"}
        </Button>
      </div>
    </form>
  );
}
