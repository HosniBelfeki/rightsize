import { useMutation } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { Link, useNavigate } from "react-router";
import { Button } from "@/components/ui/button";
import { Input, Label } from "@/components/ui/input";
import { GradeTab } from "@/components/ui/grade";
import { Wordmark } from "@/components/Wordmark";
import { api, errorMessage } from "@/lib/api";
import { useSetMe } from "@/lib/session";
import type { Grade } from "@/lib/types";

export function AuthPage({ mode }: { mode: "login" | "signup" }) {
  const navigate = useNavigate();
  const setMe = useSetMe();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");

  const auth = useMutation({
    mutationFn: () => (mode === "login" ? api.login(email, password) : api.signup(email, password)),
    onSuccess: (me) => {
      setMe(me);
      navigate("/");
    },
  });
  const demo = useMutation({
    mutationFn: api.demo,
    onSuccess: (me) => {
      setMe(me);
      navigate("/live");
    },
  });

  const submit = (e: FormEvent) => {
    e.preventDefault();
    auth.mutate();
  };
  const isSignup = mode === "signup";

  return (
    <div className="min-h-screen grid lg:grid-cols-[1.15fr_1fr]">
      {/* Pitch side */}
      <div className="relative flex flex-col justify-between border-b border-ink lg:border-b-0 lg:border-r px-10 py-10 lg:px-16">
        <Wordmark size="lg" />
        <div className="my-14 max-w-2xl">
          <p className="label mb-5">Routing proxy for AI requests</p>
          <h1 className="display text-[clamp(3.5rem,7vw,6.5rem)] leading-[0.85]">
            The smallest model<br />that does the job.
          </h1>
          <p className="mt-6 max-w-lg text-lg text-muted">
            RightSize sends each request to the lowest-footprint model that still meets your quality floor,
            and shows the carbon, energy and money it avoided. One line to change: your <span className="font-mono text-ink">base_url</span>.
          </p>
        </div>
        <LabelScale />
      </div>

      {/* Form side */}
      <div className="flex flex-col justify-center px-10 py-12 lg:px-16">
        <div className="mx-auto w-full max-w-sm">
          <Button
            size="lg"
            variant="green"
            className="w-full h-20 text-xl justify-between px-7"
            onClick={() => demo.mutate()}
            disabled={demo.isPending}
          >
            <span className="display text-4xl font-bold tracking-tight">{demo.isPending ? "Opening…" : "Try the demo"}</span>
            <span aria-hidden className="text-3xl">→</span>
          </Button>
          <p className="mt-3 text-sm text-muted">No account needed. Simulated traffic, read-only.</p>
          {demo.error && <p className="mt-2 text-sm text-grade-e">{errorMessage(demo.error)}</p>}

          <div className="my-10 flex items-center gap-4">
            <div className="h-px flex-1 bg-rule" />
            <span className="label">or {isSignup ? "create an account" : "sign in"}</span>
            <div className="h-px flex-1 bg-rule" />
          </div>

          <form onSubmit={submit} className="space-y-5">
            <div>
              <Label htmlFor="email">Email</Label>
              <Input id="email" type="email" autoComplete="email" required value={email} onChange={(e) => setEmail(e.target.value)} />
            </div>
            <div>
              <Label htmlFor="password">Password</Label>
              <Input
                id="password"
                type="password"
                autoComplete={isSignup ? "new-password" : "current-password"}
                required
                minLength={isSignup ? 8 : undefined}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
              />
              {isSignup && <p className="mt-1.5 text-xs text-muted">At least 8 characters.</p>}
            </div>
            {auth.error && (
              <p role="alert" className="border-l-2 border-grade-e pl-3 text-sm text-grade-e">
                {errorMessage(auth.error)}
              </p>
            )}
            <Button type="submit" className="w-full" disabled={auth.isPending}>
              {auth.isPending ? "…" : isSignup ? "Create account" : "Sign in"}
            </Button>
          </form>
          <p className="mt-6 text-sm text-muted">
            {isSignup ? (
              <>
                Already have an account?{" "}
                <Link to="/login" className="text-ink underline underline-offset-4">
                  Sign in
                </Link>
              </>
            ) : (
              <>
                New here?{" "}
                <Link to="/signup" className="text-ink underline underline-offset-4">
                  Create an account
                </Link>{" "}
                · includes $0.50 trial credit
              </>
            )}
          </p>
        </div>
      </div>
    </div>
  );
}

function LabelScale() {
  const rows: [Grade, string][] = [
    ["A", "← RightSize picks the greenest model that qualifies"],
    ["B", ""],
    ["C", ""],
    ["D", ""],
    ["E", "← what most apps send by default"],
  ];
  return (
    <div className="max-w-md">
      <p className="label mb-3">Eco-label · footprint per request, A to E</p>
      <div className="space-y-1.5">
        {rows.map(([g, m], i) => (
          <div key={g} className="flex items-center gap-3">
            <div style={{ width: `${42 + i * 14}%` }}>
              <GradeTab grade={g} size="sm" className="w-full" />
            </div>
            <span className="font-mono text-xs text-muted">{m}</span>
          </div>
        ))}
      </div>
    </div>
  );
}
