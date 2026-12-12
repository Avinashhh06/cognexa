import React, { useState } from "react";
import { NavLink, useNavigate } from "react-router-dom";
import {
  Activity,
  Bell,
  BookOpen,
  Bot,
  Building2,
  Calendar,
  ClipboardCheck,
  FileText,
  GraduationCap,
  LayoutDashboard,
  LogOut,
  Menu,
  ShieldCheck,
  Users,
  X,
} from "lucide-react";
import { useQuery } from "@tanstack/react-query";
import { apiRequest } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { Backdrop } from "@/components/fx/Backdrop";
import { motion } from "framer-motion";
import { Badge, Button, cn } from "@/components/ui/primitives";
import type { NotificationItem } from "@/types/api";

interface NavItem {
  to: string;
  label: string;
  icon: React.ComponentType<{ className?: string }>;
}

export function AppShell({ title, children }: { title: string; children: React.ReactNode }) {
  const { user, logout, hasRole } = useAuth();
  const navigate = useNavigate();
  const [mobileOpen, setMobileOpen] = useState(false);

  const { data: notifications = [] } = useQuery({
    queryKey: ["notifications"],
    queryFn: () => apiRequest<NotificationItem[]>("/notifications?unread_only=true"),
    enabled: Boolean(user),
  });

  const navItems: NavItem[] = [];
  if (hasRole("student") && !hasRole("teacher", "institution_admin", "platform_admin")) {
    navItems.push(
      { to: "/student", label: "Dashboard", icon: LayoutDashboard },
      { to: "/student/curriculum", label: "Curriculum", icon: BookOpen },
      { to: "/student/assignments", label: "Assignments", icon: ClipboardCheck },
      { to: "/student/planner", label: "Study Planner", icon: Calendar },
      { to: "/student/tutor", label: "AI Tutor", icon: Bot },
      { to: "/student/analytics", label: "Progress & Gaps", icon: Activity },
    );
  }
  if (hasRole("teacher")) {
    navItems.push(
      { to: "/teacher", label: "Teacher Studio", icon: LayoutDashboard },
      { to: "/teacher/curricula", label: "Curricula & AI", icon: BookOpen },
      { to: "/teacher/assignments", label: "Assignments", icon: ClipboardCheck },
      { to: "/teacher/documents", label: "Knowledge & RAG", icon: FileText },
      { to: "/teacher/runs", label: "AI History", icon: Bot },
    );
  }
  if (hasRole("institution_admin")) {
    navItems.push(
      { to: "/institution", label: "Institution", icon: Building2 },
    );
  }
  if (hasRole("platform_admin")) {
    navItems.push(
      { to: "/platform", label: "Platform Ops", icon: ShieldCheck },
    );
  }

  const handleLogout = async () => {
    await logout();
    navigate("/login");
  };

  return (
    <div className="relative flex min-h-screen">
      <Backdrop />
      {/* Sidebar */}
      <aside
        className={cn(
          "fixed inset-y-0 left-0 z-30 flex w-64 flex-col border-r border-white/5 bg-[#0a0c20]/80 backdrop-blur-xl transition-transform lg:static lg:translate-x-0",
          mobileOpen ? "translate-x-0" : "-translate-x-full",
        )}
      >
        <div className="flex items-center justify-between border-b border-white/5 px-5 py-4">
          <div className="flex items-center gap-2.5">
            <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-gradient-to-br from-brand-600 to-accent text-white shadow-glow">
              <GraduationCap className="h-5 w-5" />
            </div>
            <div>
              <p className="font-display text-sm font-bold tracking-tight text-slate-900">COGNEXA</p>
              <p className="text-[11px] text-slate-500">Adaptive Learning</p>
            </div>
          </div>
          <button className="lg:hidden" onClick={() => setMobileOpen(false)} aria-label="Close navigation">
            <X className="h-5 w-5 text-slate-500" />
          </button>
        </div>

        <nav className="flex-1 space-y-1 p-3">
          {navItems.map((item) => {
            const Icon = item.icon;
            return (
              <NavLink
                key={item.to}
                to={item.to}
                end={item.to === "/student" || item.to === "/teacher" || item.to === "/institution" || item.to === "/platform"}
                onClick={() => setMobileOpen(false)}
                className={({ isActive }) =>
                  cn(
                    "group relative flex items-center gap-3 rounded-lg px-3 py-2.5 text-sm font-medium transition-all duration-200",
                    isActive
                      ? "bg-brand-500/15 text-slate-900 shadow-[inset_0_0_0_1px_rgba(139,123,255,.35)]"
                      : "text-slate-600 hover:translate-x-1 hover:bg-white/5 hover:text-slate-900",
                  )
                }
              >
                {({ isActive }) => (
                  <>
                    {isActive && <motion.span layoutId="nav-pill" className="absolute inset-y-1.5 left-0 w-1 rounded-full bg-accent" />}
                    <Icon className={cn("h-4 w-4 transition-transform duration-200 group-hover:scale-110", isActive && "text-accent")} />
                    {item.label}
                  </>
                )}
              </NavLink>
            );
          })}
        </nav>

        <div className="border-t border-white/5 p-4">
          <div className="mb-3 flex items-center justify-between">
            <div className="min-w-0">
              <p className="truncate text-sm font-medium text-slate-900">{user?.full_name}</p>
              <p className="truncate text-xs text-slate-500">{user?.email}</p>
            </div>
          </div>
          <div className="mb-3 flex flex-wrap gap-1">
            {user?.roles.map((r) => (
              <Badge key={r} tone="blue">
                {r}
              </Badge>
            ))}
          </div>
          <Button variant="outline" size="sm" className="w-full" onClick={handleLogout}>
            <LogOut className="h-3.5 w-3.5" /> Sign Out
          </Button>
        </div>
      </aside>

      {/* Main Content */}
      <div className="flex flex-1 flex-col min-w-0">
        <header className="sticky top-0 z-20 flex items-center justify-between border-b border-white/5 bg-[#080a1c]/70 px-6 py-3.5 backdrop-blur-xl">
          <div className="flex items-center gap-3">
            <button className="lg:hidden" onClick={() => setMobileOpen(true)} aria-label="Open navigation">
              <Menu className="h-5 w-5 text-slate-700" />
            </button>
            <h1 className="text-lg font-semibold text-slate-900">{title}</h1>
          </div>
          <div className="flex items-center gap-3">
            <div className="relative flex items-center gap-1.5 rounded-full border border-white/10 bg-white/5 px-3 py-1.5 text-xs font-medium text-slate-700 transition hover:border-brand-500/60">
              <Bell className="h-3.5 w-3.5 text-accent-warm" />
              <span>{notifications.length}</span>
            </div>
            <div className="hidden sm:flex items-center gap-1.5 text-xs text-slate-500">
              <Users className="h-3.5 w-3.5" />
              <span>Learn Smarter. Adapt Faster.</span>
            </div>
          </div>
        </header>

        <motion.main key={title} initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.35 }} className="flex-1 p-6">
          {children}
        </motion.main>
      </div>
    </div>
  );
}
