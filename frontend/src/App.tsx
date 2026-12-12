import React from "react";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { AuthProvider, ProtectedRoute, defaultRouteForRoles, useAuth } from "@/lib/auth";
import { AppShell } from "@/components/layout/AppShell";
import { LoginPage } from "@/pages/auth/LoginPage";
import { RegisterPage } from "@/pages/auth/RegisterPage";
import { StudentDashboard } from "@/pages/student/StudentDashboard";
import { StudentCurriculumPage } from "@/pages/student/StudentCurriculumPage";
import { StudentAssignmentsPage } from "@/pages/student/StudentAssignmentsPage";
import { StudentPlannerPage } from "@/pages/student/StudentPlannerPage";
import { StudentTutorPage } from "@/pages/student/StudentTutorPage";
import { StudentAnalyticsPage } from "@/pages/student/StudentAnalyticsPage";
import { TeacherDashboard } from "@/pages/teacher/TeacherDashboard";
import { InstitutionDashboard } from "@/pages/admin/InstitutionDashboard";
import { PlatformDashboard } from "@/pages/admin/PlatformDashboard";

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      staleTime: 30_000,
      retry: 1,
    },
  },
});

function RootRedirect() {
  const { user, loading } = useAuth();
  if (loading) return null;
  if (!user) return <Navigate to="/login" replace />;
  return <Navigate to={defaultRouteForRoles(user.roles)} replace />;
}

export function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <AuthProvider>
        <BrowserRouter>
          <Routes>
            <Route path="/" element={<RootRedirect />} />
            <Route path="/login" element={<LoginPage />} />
            <Route path="/register" element={<RegisterPage />} />

            {/* Student Portal */}
            <Route
              path="/student"
              element={
                <ProtectedRoute allowedRoles={["student"]}>
                  <AppShell title="Student Dashboard"><StudentDashboard /></AppShell>
                </ProtectedRoute>
              }
            />
            <Route
              path="/student/curriculum"
              element={
                <ProtectedRoute allowedRoles={["student"]}>
                  <AppShell title="Curriculum & Topics"><StudentCurriculumPage /></AppShell>
                </ProtectedRoute>
              }
            />
            <Route
              path="/student/assignments"
              element={
                <ProtectedRoute allowedRoles={["student"]}>
                  <AppShell title="Assignments & Results"><StudentAssignmentsPage /></AppShell>
                </ProtectedRoute>
              }
            />
            <Route
              path="/student/planner"
              element={
                <ProtectedRoute allowedRoles={["student"]}>
                  <AppShell title="Adaptive Study Planner"><StudentPlannerPage /></AppShell>
                </ProtectedRoute>
              }
            />
            <Route
              path="/student/tutor"
              element={
                <ProtectedRoute allowedRoles={["student"]}>
                  <AppShell title="AI Tutor"><StudentTutorPage /></AppShell>
                </ProtectedRoute>
              }
            />
            <Route
              path="/student/analytics"
              element={
                <ProtectedRoute allowedRoles={["student"]}>
                  <AppShell title="Progress & Knowledge Gaps"><StudentAnalyticsPage /></AppShell>
                </ProtectedRoute>
              }
            />

            {/* Teacher Portal */}
            <Route
              path="/teacher/*"
              element={
                <ProtectedRoute allowedRoles={["teacher"]}>
                  <AppShell title="Teacher Studio"><TeacherDashboard /></AppShell>
                </ProtectedRoute>
              }
            />

            {/* Institution Admin Portal */}
            <Route
              path="/institution/*"
              element={
                <ProtectedRoute allowedRoles={["institution_admin"]}>
                  <AppShell title="Institution Administration"><InstitutionDashboard /></AppShell>
                </ProtectedRoute>
              }
            />

            {/* Platform Admin Portal */}
            <Route
              path="/platform/*"
              element={
                <ProtectedRoute allowedRoles={["platform_admin"]}>
                  <AppShell title="Platform Operations"><PlatformDashboard /></AppShell>
                </ProtectedRoute>
              }
            />
          </Routes>
        </BrowserRouter>
      </AuthProvider>
    </QueryClientProvider>
  );
}

export default App;
