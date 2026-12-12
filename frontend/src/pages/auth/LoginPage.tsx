import React, { useState } from "react";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { Link, useNavigate } from "react-router-dom";
import { GraduationCap } from "lucide-react";
import { defaultRouteForRoles, useAuth } from "@/lib/auth";
import { motion } from "framer-motion";
import { Backdrop } from "@/components/fx/Backdrop";
import { Scene3D } from "@/components/fx/Scene3D";
import { Tilt } from "@/components/fx/Tilt";
import { Button, Card, CardContent, ErrorBanner, Input, Label } from "@/components/ui/primitives";

const loginSchema = z.object({
  email: z.string().email("Enter a valid email address"),
  password: z.string().min(1, "Password is required"),
});

type LoginForm = z.infer<typeof loginSchema>;

export function LoginPage() {
  const { login } = useAuth();
  const navigate = useNavigate();
  const [error, setError] = useState<string | null>(null);

  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<LoginForm>({ resolver: zodResolver(loginSchema) });

  const onSubmit = async (data: LoginForm) => {
    setError(null);
    try {
      const user = await login(data.email, data.password);
      navigate(defaultRouteForRoles(user.roles), { replace: true });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to sign in.");
    }
  };

  return (
    <div className="relative grid min-h-screen items-center gap-8 overflow-hidden p-4 lg:grid-cols-[1.1fr_0.9fr] lg:px-16">
      <Backdrop intense />

      {/* Left: 3D hero (desktop only) */}
      <section className="hidden lg:block">
        <motion.div initial={{ opacity: 0, scale: 0.9 }} animate={{ opacity: 1, scale: 1 }} transition={{ duration: 0.9, ease: [0.2, 0.8, 0.2, 1] }}>
          <Scene3D size={440} />
        </motion.div>
        <motion.div initial={{ opacity: 0, y: 16 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: 0.35, duration: 0.6 }} className="mx-auto mt-4 max-w-lg text-center">
          <h2 className="text-sheen text-3xl font-bold leading-tight">Your curriculum, rebuilt around how you learn.</h2>
          <p className="mt-3 text-sm leading-relaxed text-slate-500">
            Adaptive study plans, an AI tutor grounded in your course material, and mastery tracking for every topic.
          </p>
        </motion.div>
      </section>

      {/* Right: sign-in card */}
      <motion.div
        initial={{ opacity: 0, y: 28, rotateX: 8 }}
        animate={{ opacity: 1, y: 0, rotateX: 0 }}
        transition={{ duration: 0.6, ease: [0.2, 0.8, 0.2, 1] }}
        className="mx-auto w-full max-w-md"
      >
        <Tilt max={5}>
          <Card className="w-full shadow-glow">
            <CardContent className="p-8">
              <div className="mb-6 flex items-center gap-3">
                <div className="flex h-11 w-11 items-center justify-center rounded-xl bg-gradient-to-br from-brand-600 to-accent text-white shadow-glow">
                  <GraduationCap className="h-6 w-6" />
                </div>
                <div>
                  <h1 className="text-xl font-bold text-slate-900">COGNEXA</h1>
                  <p className="text-xs text-slate-500">Learn Smarter. Adapt Faster. Achieve More.</p>
                </div>
              </div>

              {error && <div className="mb-4"><ErrorBanner message={error} /></div>}

              <form onSubmit={handleSubmit(onSubmit)} className="space-y-4">
                <div>
                  <Label htmlFor="email">Email</Label>
                  <Input id="email" type="email" placeholder="learner@school.edu" {...register("email")} />
                  {errors.email && <p className="mt-1 text-xs text-rose-600">{errors.email.message}</p>}
                </div>

                <div>
                  <Label htmlFor="password">Password</Label>
                  <Input id="password" type="password" placeholder="••••••••••" {...register("password")} />
                  {errors.password && <p className="mt-1 text-xs text-rose-600">{errors.password.message}</p>}
                </div>

                <Button type="submit" className="w-full" size="lg" disabled={isSubmitting}>
                  {isSubmitting ? "Signing in..." : "Sign In"}
                </Button>
              </form>

              <p className="mt-6 text-center text-xs text-slate-500">
                New to COGNEXA?{" "}
                <Link to="/register" className="font-semibold text-brand-400 hover:text-accent hover:underline">
                  Create an account
                </Link>
              </p>
            </CardContent>
          </Card>
        </Tilt>
      </motion.div>
    </div>
  );
}
