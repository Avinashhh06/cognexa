import React, { useState } from "react";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { Link, useNavigate } from "react-router-dom";
import { GraduationCap } from "lucide-react";
import { useAuth } from "@/lib/auth";
import { Backdrop } from "@/components/fx/Backdrop";
import { Tilt } from "@/components/fx/Tilt";
import { motion } from "framer-motion";
import { Button, Card, CardContent, ErrorBanner, Input, Label } from "@/components/ui/primitives";

const registerSchema = z.object({
  full_name: z.string().min(2, "Full name must be at least 2 characters"),
  email: z.string().email("Enter a valid email address"),
  password: z
    .string()
    .min(10, "Password must be at least 10 characters")
    .regex(/[A-Za-z]/, "Must contain at least one letter")
    .regex(/[0-9]/, "Must contain at least one digit"),
  role: z.enum(["student", "teacher"]),
});

type RegisterForm = z.infer<typeof registerSchema>;

export function RegisterPage() {
  const { register: registerUser, login } = useAuth();
  const navigate = useNavigate();
  const [error, setError] = useState<string | null>(null);

  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<RegisterForm>({
    resolver: zodResolver(registerSchema),
    defaultValues: { role: "student" },
  });

  const onSubmit = async (data: RegisterForm) => {
    setError(null);
    try {
      await registerUser(data);
      await login(data.email, data.password);
      navigate(data.role === "teacher" ? "/teacher" : "/student", { replace: true });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Registration failed.");
    }
  };

  return (
    <div className="flex min-h-screen items-center justify-center p-4">
      <Backdrop intense />
      <motion.div initial={{ opacity: 0, y: 24, rotateX: 8 }} animate={{ opacity: 1, y: 0, rotateX: 0 }} transition={{ duration: 0.6, ease: [0.2, 0.8, 0.2, 1] }} className="w-full max-w-md">
      <Tilt max={5}>
      <Card className="w-full shadow-glow">
        <CardContent className="p-8">
          <div className="mb-6 flex items-center gap-3">
            <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-gradient-to-br from-brand-600 to-accent text-white shadow-glow">
              <GraduationCap className="h-6 w-6" />
            </div>
            <div>
              <h1 className="text-xl font-bold text-slate-900">Create COGNEXA Account</h1>
              <p className="text-xs text-slate-500">Adaptive learning powered by verified evidence</p>
            </div>
          </div>

          {error && <div className="mb-4"><ErrorBanner message={error} /></div>}

          <form onSubmit={handleSubmit(onSubmit)} className="space-y-4">
            <div>
              <Label htmlFor="full_name">Full Name</Label>
              <Input id="full_name" placeholder="Ada Lovelace" {...register("full_name")} />
              {errors.full_name && <p className="mt-1 text-xs text-rose-600">{errors.full_name.message}</p>}
            </div>

            <div>
              <Label htmlFor="email">Email</Label>
              <Input id="email" type="email" placeholder="ada@school.edu" {...register("email")} />
              {errors.email && <p className="mt-1 text-xs text-rose-600">{errors.email.message}</p>}
            </div>

            <div>
              <Label htmlFor="password">Password (10+ chars, letters & digits)</Label>
              <Input id="password" type="password" {...register("password")} />
              {errors.password && <p className="mt-1 text-xs text-rose-600">{errors.password.message}</p>}
            </div>

            <div>
              <Label htmlFor="role">Role</Label>
              <select
                id="role"
                className="w-full rounded-lg border border-slate-300 bg-black/25 px-3 py-2.5 text-sm text-slate-900"
                {...register("role")}
              >
                <option value="student">Student</option>
                <option value="teacher">Teacher (when enabled)</option>
              </select>
            </div>

            <Button type="submit" className="w-full" disabled={isSubmitting}>
              {isSubmitting ? "Creating account..." : "Create Account"}
            </Button>
          </form>

          <p className="mt-6 text-center text-xs text-slate-500">
            Already registered?{" "}
            <Link to="/login" className="font-medium text-brand-600 hover:underline">
              Sign in
            </Link>
          </p>
        </CardContent>
      </Card>
      </Tilt>
      </motion.div>
    </div>
  );
}
