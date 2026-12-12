import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { apiRequest } from "@/lib/api";
import { Badge, Button, Card, CardContent, CardHeader, CardTitle, EmptyState, Input, Label } from "@/components/ui/primitives";
import type { PlatformOverview } from "@/types/api";

interface Institution {
  id: string;
  name: string;
  slug: string;
  is_active: boolean;
}

interface SchoolClass {
  id: string;
  institution_id: string;
  name: string;
  academic_year: string | null;
}

export function InstitutionDashboard() {
  const qc = useQueryClient();
  const [className, setClassName] = useState("");
  const [selectedInstId, setSelectedInstId] = useState("");

  const { data: overview } = useQuery({
    queryKey: ["admin-overview"],
    queryFn: () => apiRequest<PlatformOverview>("/admin/overview"),
  });
  const { data: institutions = [] } = useQuery({
    queryKey: ["institutions"],
    queryFn: () => apiRequest<Institution[]>("/admin/institutions"),
  });
  const { data: classes = [] } = useQuery({
    queryKey: ["classes"],
    queryFn: () => apiRequest<SchoolClass[]>("/admin/classes"),
  });

  const createClassMut = useMutation({
    mutationFn: () =>
      apiRequest("/admin/classes", {
        method: "POST",
        body: JSON.stringify({
          institution_id: selectedInstId || institutions[0]?.id,
          name: className,
          academic_year: "2026-2027",
        }),
      }),
    onSuccess: () => {
      setClassName("");
      void qc.invalidateQueries({ queryKey: ["classes"] });
    },
  });

  return (
    <div className="space-y-6">
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <Card>
          <CardContent>
            <p className="text-xs text-slate-500">Classes</p>
            <p className="mt-1 text-2xl font-bold">{classes.length}</p>
          </CardContent>
        </Card>
        <Card>
          <CardContent>
            <p className="text-xs text-slate-500">Curricula</p>
            <p className="mt-1 text-2xl font-bold">{overview?.counts.curricula ?? 0}</p>
          </CardContent>
        </Card>
        <Card>
          <CardContent>
            <p className="text-xs text-slate-500">Assignments</p>
            <p className="mt-1 text-2xl font-bold">{overview?.counts.assignments ?? 0}</p>
          </CardContent>
        </Card>
        <Card>
          <CardContent>
            <p className="text-xs text-slate-500">Submissions</p>
            <p className="mt-1 text-2xl font-bold">{overview?.counts.submissions ?? 0}</p>
          </CardContent>
        </Card>
      </div>

      <Card>
        <CardHeader>
          <CardTitle>Create Class</CardTitle>
        </CardHeader>
        <CardContent className="flex flex-wrap items-end gap-3">
          <div className="w-60">
            <Label htmlFor="inst">Institution</Label>
            <select
              id="inst"
              className="w-full rounded-lg border border-slate-300 bg-black/25 px-3 py-2 text-sm text-slate-900"
              value={selectedInstId || institutions[0]?.id || ""}
              onChange={(e) => setSelectedInstId(e.target.value)}
            >
              {institutions.map((i) => (
                <option key={i.id} value={i.id}>{i.name}</option>
              ))}
            </select>
          </div>
          <div className="w-60">
            <Label htmlFor="cname">Class Name</Label>
            <Input id="cname" placeholder="Grade 10 — Section A" value={className} onChange={(e) => setClassName(e.target.value)} />
          </div>
          <Button onClick={() => createClassMut.mutate()} disabled={!className || institutions.length === 0}>
            Create Class
          </Button>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Managed Classes</CardTitle>
        </CardHeader>
        <CardContent>
          {classes.length === 0 ? (
            <EmptyState title="No classes yet" description="Create a class above to begin enrolling students." />
          ) : (
            <div className="space-y-2">
              {classes.map((c) => (
                <div key={c.id} className="flex items-center justify-between rounded-lg border border-slate-200 px-3 py-2 text-sm">
                  <span className="font-medium text-slate-900">{c.name}</span>
                  <Badge tone="blue">{c.academic_year || "Active"}</Badge>
                </div>
              ))}
            </div>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
