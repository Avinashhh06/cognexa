import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { apiRequest } from "@/lib/api";
import { Badge, Button, Card, CardContent, CardHeader, CardTitle, Input, Label } from "@/components/ui/primitives";
import type { AgentRun, PlatformOverview, User } from "@/types/api";

export function PlatformDashboard() {
  const qc = useQueryClient();
  const [instName, setInstName] = useState("");
  const [instSlug, setInstSlug] = useState("");

  const { data: overview } = useQuery({
    queryKey: ["admin-overview"],
    queryFn: () => apiRequest<PlatformOverview>("/admin/overview"),
  });
  const { data: users = [] } = useQuery({
    queryKey: ["admin-users"],
    queryFn: () => apiRequest<User[]>("/admin/users"),
  });
  const { data: runs = [] } = useQuery({
    queryKey: ["agent-runs"],
    queryFn: () => apiRequest<AgentRun[]>("/ai/runs"),
  });

  const createInstMut = useMutation({
    mutationFn: () =>
      apiRequest("/admin/institutions", {
        method: "POST",
        body: JSON.stringify({ name: instName, slug: instSlug }),
      }),
    onSuccess: () => {
      setInstName("");
      setInstSlug("");
      void qc.invalidateQueries({ queryKey: ["admin-overview"] });
      void qc.invalidateQueries({ queryKey: ["institutions"] });
    },
  });

  return (
    <div className="space-y-6">
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <Card>
          <CardContent>
            <p className="text-xs text-slate-500">Total Users</p>
            <p className="mt-1 text-2xl font-bold">{overview?.counts.users ?? 0}</p>
          </CardContent>
        </Card>
        <Card>
          <CardContent>
            <p className="text-xs text-slate-500">Institutions</p>
            <p className="mt-1 text-2xl font-bold">{overview?.counts.institutions ?? 0}</p>
          </CardContent>
        </Card>
        <Card>
          <CardContent>
            <p className="text-xs text-slate-500">RAG Vector Index</p>
            <div className="mt-1 flex items-center gap-2">
              <Badge tone={overview?.rag_status.ok ? "emerald" : "amber"}>
                {overview?.rag_status.ok ? "Healthy" : "Standby / Local"}
              </Badge>
            </div>
          </CardContent>
        </Card>
        <Card>
          <CardContent>
            <p className="text-xs text-slate-500">Agent Runs</p>
            <p className="mt-1 text-2xl font-bold">{overview?.counts.agent_runs ?? 0}</p>
          </CardContent>
        </Card>
      </div>

      <Card>
        <CardHeader>
          <CardTitle>Create Institution</CardTitle>
        </CardHeader>
        <CardContent className="flex flex-wrap items-end gap-3">
          <div className="w-60">
            <Label htmlFor="iname">Name</Label>
            <Input id="iname" placeholder="Lincoln High School" value={instName} onChange={(e) => setInstName(e.target.value)} />
          </div>
          <div className="w-48">
            <Label htmlFor="islug">Slug</Label>
            <Input id="islug" placeholder="lincoln-high" value={instSlug} onChange={(e) => setInstSlug(e.target.value)} />
          </div>
          <Button onClick={() => createInstMut.mutate()} disabled={!instName || !instSlug}>
            Add Institution
          </Button>
        </CardContent>
      </Card>

      <div className="grid gap-6 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>Platform Users ({users.length})</CardTitle>
          </CardHeader>
          <CardContent>
            <div className="space-y-2">
              {users.slice(0, 10).map((u) => (
                <div key={u.id} className="flex items-center justify-between rounded-lg border border-slate-200 px-3 py-2 text-xs">
                  <div>
                    <p className="font-semibold text-slate-900">{u.full_name}</p>
                    <p className="text-slate-500">{u.email}</p>
                  </div>
                  <div className="flex gap-1">
                    {u.roles.map((r) => (
                      <Badge key={r} tone="blue">{r}</Badge>
                    ))}
                  </div>
                </div>
              ))}
            </div>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Agent Execution Monitor</CardTitle>
          </CardHeader>
          <CardContent>
            <div className="space-y-2">
              {runs.slice(0, 10).map((r) => (
                <div key={r.id} className="flex items-center justify-between rounded-lg border border-slate-200 px-3 py-2 text-xs">
                  <span className="font-medium text-slate-800">{r.agent_name}</span>
                  <div className="flex items-center gap-2">
                    <span className="text-slate-500">{r.model || "deterministic"}</span>
                    <Badge tone={r.status === "succeeded" ? "emerald" : "rose"}>{r.status}</Badge>
                  </div>
                </div>
              ))}
            </div>
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
