import { ArrowRight, Download, Gauge, Leaf, Route, ShieldCheck, Workflow } from "lucide-react";
import Link from "next/link";
import { FaqList } from "@/components/marketing/faq-list";
import { IntegrationTabs } from "@/components/marketing/integration-tabs";
import { Pricing, PRICING_NOTE } from "@/components/marketing/pricing";
import { RoutingDemo } from "@/components/marketing/routing-demo";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { appUrl } from "@/lib/config";

const STEPS = [
  {
    icon: Workflow,
    title: "Point your agent at RightSize",
    text: "Change the base URL in Claude Code, OpenCode, Cursor or your SDK, and ask for the model rightsize/auto. Nothing else changes.",
  },
  {
    icon: Route,
    title: "Each request is sized",
    text: "The router reads the request, detects the task (coding, agents, writing, math...) and its difficulty, and sets a quality floor.",
  },
  {
    icon: Leaf,
    title: "The greenest model that qualifies answers",
    text: "Among the models above the floor and under your latency cap, the one with the lowest carbon footprint gets the request, with automatic fallback.",
  },
  {
    icon: Gauge,
    title: "You see what you saved",
    text: "Every decision is logged with its CO₂, energy, water and real cost, next to what the default model would have used.",
  },
];

const RESULTS = [
  { value: "59.3%", label: "CO₂ avoided", hint: "vs. the best model per task" },
  { value: "94.7%", label: "quality kept", hint: "of the best model's benchmark score" },
  { value: "0", label: "decisions below the floor", hint: "over 29 weeks and 8 tasks" },
  { value: "2%", label: "from a hindsight oracle", hint: "that knew next week's footprint" },
];

export default function LandingPage() {
  return (
    <>
      <section className="relative overflow-hidden border-b">
        <div className="absolute inset-0 -z-10 bg-[radial-gradient(ellipse_at_top_left,var(--color-accent),transparent_60%)]" />
        <div className="mx-auto grid max-w-6xl items-center gap-12 px-4 py-16 md:py-24 lg:grid-cols-2">
          <div className="space-y-6">
            <Badge variant="secondary" className="gap-1">
              <Leaf className="size-3" /> OpenAI- and Anthropic-compatible routing proxy
            </Badge>
            <h1 className="text-4xl font-semibold tracking-tight text-balance sm:text-5xl">
              The greenest AI model that still does the job, for every request.
            </h1>
            <p className="max-w-xl text-lg text-muted-foreground text-pretty">
              RightSize sits between your agents and your models. It sends each request to the lowest-carbon model that
              meets your quality floor, and shows you the CO₂, energy, water and money you saved.
            </p>
            <div className="flex flex-wrap gap-3">
              <Button asChild size="lg" className="h-10 px-4">
                <Link href="/download">
                  <Download /> Download free
                </Link>
              </Button>
              <Button asChild size="lg" variant="outline" className="h-10 px-4">
                <a href={appUrl("/sign-up")}>
                  Try hosted (200 free requests) <ArrowRight />
                </a>
              </Button>
            </div>
            <p className="flex items-center gap-2 text-sm text-muted-foreground">
              <ShieldCheck className="size-4 text-primary" /> Your prompts are never stored. Bring your own key.
            </p>
          </div>
          <RoutingDemo />
        </div>
      </section>

      <section id="how" className="mx-auto max-w-6xl scroll-mt-16 px-4 py-20">
        <h2 className="text-3xl font-semibold tracking-tight">How it works</h2>
        <p className="mt-2 max-w-2xl text-muted-foreground">
          One proxy, two formats (OpenAI <code>/v1/chat/completions</code> and Anthropic <code>/v1/messages</code>),
          the same routing engine whether you run it locally or use ours.
        </p>
        <div className="mt-10 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {STEPS.map((s, i) => (
            <Card key={s.title}>
              <CardHeader>
                <div className="mb-2 flex size-9 items-center justify-center rounded-lg bg-primary/10 text-primary">
                  <s.icon className="size-5" />
                </div>
                <CardTitle className="text-base">
                  {i + 1}. {s.title}
                </CardTitle>
                <CardDescription>{s.text}</CardDescription>
              </CardHeader>
            </Card>
          ))}
        </div>
      </section>

      <section id="results" className="scroll-mt-16 border-y bg-muted/40">
        <div className="mx-auto max-w-6xl px-4 py-20">
          <h2 className="text-3xl font-semibold tracking-tight">Proven on 29 weeks of real data</h2>
          <p className="mt-2 max-w-2xl text-muted-foreground">
            Walk-forward backtest: every week, RightSize picked one model per task using only the data available that
            day, and was scored on the real footprint of the following week. 82 models, 8 providers, 8 tasks.
          </p>
          <div className="mt-10 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            {RESULTS.map((r) => (
              <Card key={r.label}>
                <CardContent className="space-y-1">
                  <p className="text-4xl font-semibold text-primary">{r.value}</p>
                  <p className="font-medium">{r.label}</p>
                  <p className="text-sm text-muted-foreground">{r.hint}</p>
                </CardContent>
              </Card>
            ))}
          </div>
          <p className="mt-6 text-sm text-muted-foreground">
            By comparison, using one flagship model for everything saves 17% on average but emits 45% more than the
            baseline in its worst week. Method and data: see the repository&apos;s METHODOLOGY.md.
          </p>
        </div>
      </section>

      <section id="integrations" className="mx-auto max-w-6xl scroll-mt-16 px-4 py-20">
        <div className="grid gap-10 lg:grid-cols-[1fr_1.4fr]">
          <div className="space-y-4">
            <h2 className="text-3xl font-semibold tracking-tight">Works with the tools you already use</h2>
            <p className="text-muted-foreground">
              Claude Code, OpenCode, Cursor, and the OpenAI and Anthropic SDKs. Tool use and streaming pass through
              untouched; only the model changes.
            </p>
            <ul className="space-y-2 text-sm">
              <li>
                <strong>rightsize/auto</strong>: the router detects the task from each request.
              </li>
              <li>
                <strong>rightsize/agentic</strong>, <strong>rightsize/coding</strong>...: force a task when you know it.
              </li>
              <li>Any explicit model name is passed through unchanged.</li>
            </ul>
            <Button asChild variant="outline">
              <Link href="/download">
                Full setup guide <ArrowRight />
              </Link>
            </Button>
          </div>
          <IntegrationTabs />
        </div>
      </section>

      <section id="pricing" className="scroll-mt-16 border-y bg-muted/40">
        <div className="mx-auto max-w-6xl px-4 py-20">
          <h2 className="text-3xl font-semibold tracking-tight">Pricing</h2>
          <p className="mt-2 max-w-2xl text-muted-foreground">Start free on your machine. Go hosted when your team needs it.</p>
          <div className="mt-10">
            <Pricing />
          </div>
          <p className="mt-6 max-w-3xl text-sm text-muted-foreground">{PRICING_NOTE}</p>
        </div>
      </section>

      <section className="mx-auto max-w-3xl px-4 py-20">
        <h2 className="text-3xl font-semibold tracking-tight">Questions</h2>
        <div className="mt-6">
          <FaqList limit={4} />
        </div>
        <Button asChild variant="link" className="mt-4 px-0">
          <Link href="/faq">
            All questions <ArrowRight />
          </Link>
        </Button>
      </section>
    </>
  );
}
