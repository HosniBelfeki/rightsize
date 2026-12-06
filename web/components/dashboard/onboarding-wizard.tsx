"use client";

import { Check, CircleCheck, Loader2 } from "lucide-react";
import Link from "next/link";
import { useState } from "react";
import { toast } from "sonner";
import { CodeBlock } from "@/components/code-block";
import { IntegrationTabs } from "@/components/marketing/integration-tabs";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardFooter, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { createKey, createOrg, saveProviderCredential, sendTestRequest } from "@/lib/api";
import { TRIAL_REQUESTS } from "@/lib/config";
import { fmtGrams } from "@/lib/format";
import { curlTest, hostedTarget } from "@/lib/snippets";
import type { TestResult } from "@/lib/types";
import { cn } from "@/lib/utils";

const STEPS = ["Organization", "Gateway key", "API key", "Agent config", "Test request"];

export function OnboardingWizard() {
  const [step, setStep] = useState(0);
  const [busy, setBusy] = useState(false);
  const [orgName, setOrgName] = useState("");
  const [gatewayKey, setGatewayKey] = useState("");
  const [gatewayLast4, setGatewayLast4] = useState<string | null>(null);
  const [secret, setSecret] = useState<string | null>(null);
  const [result, setResult] = useState<TestResult | null>(null);

  async function run<T>(fn: () => Promise<T>, then: (v: T) => void) {
    setBusy(true);
    try {
      then(await fn());
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Something went wrong.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="space-y-6">
      <ol className="flex flex-wrap gap-2">
        {STEPS.map((s, i) => (
          <li
            key={s}
            className={cn(
              "flex items-center gap-1.5 rounded-full border px-3 py-1 text-xs",
              i === step && "border-primary bg-primary/10 text-primary",
              i < step && "text-muted-foreground",
            )}
          >
            {i < step ? <Check className="size-3" /> : <span>{i + 1}.</span>} {s}
          </li>
        ))}
      </ol>

      {step === 0 && (
        <Card>
          <CardHeader>
            <CardTitle>Create your organization</CardTitle>
            <CardDescription>
              Keys, logs, routing policy and the team all belong to it. You start with {TRIAL_REQUESTS} free trial
              requests.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-1.5">
            <Label htmlFor="org">Organization name</Label>
            <Input id="org" value={orgName} onChange={(e) => setOrgName(e.target.value)} placeholder="Acme Robotics" />
          </CardContent>
          <CardFooter>
            <Button disabled={busy || orgName.trim().length < 2} onClick={() => run(() => createOrg(orgName.trim()), () => setStep(1))}>
              {busy && <Loader2 className="animate-spin" />} Continue
            </Button>
          </CardFooter>
        </Card>
      )}

      {step === 1 && (
        <Card>
          <CardHeader>
            <CardTitle>Paste your Vercel AI Gateway key</CardTitle>
            <CardDescription>
              You pay model tokens to your provider with your own key. We test it now, store it encrypted (AES-GCM) and
              never show it again in full.{" "}
              <a href="https://vercel.com/ai-gateway" target="_blank" rel="noopener noreferrer" className="underline">
                Get a key
              </a>
              .
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-1.5">
            <Label htmlFor="gw">AI Gateway API key</Label>
            <Input
              id="gw"
              type="password"
              autoComplete="off"
              value={gatewayKey}
              onChange={(e) => setGatewayKey(e.target.value)}
              placeholder="vck_…"
            />
            {gatewayLast4 && (
              <p className="flex items-center gap-1.5 text-sm text-primary">
                <CircleCheck className="size-4" /> Key works. Saved as …{gatewayLast4}
              </p>
            )}
          </CardContent>
          <CardFooter className="gap-2">
            <Button variant="ghost" onClick={() => setStep(0)}>
              Back
            </Button>
            <Button
              disabled={busy || !gatewayKey}
              onClick={() =>
                run(
                  () => saveProviderCredential(gatewayKey),
                  (c) => {
                    setGatewayLast4(c.last4);
                    setGatewayKey("");
                    setStep(2);
                  },
                )
              }
            >
              {busy && <Loader2 className="animate-spin" />} Test and save
            </Button>
          </CardFooter>
        </Card>
      )}

      {step === 2 && (
        <Card>
          <CardHeader>
            <CardTitle>Create your RightSize API key</CardTitle>
            <CardDescription>Your agents send this key to our proxy. It is shown once: copy it now.</CardDescription>
          </CardHeader>
          <CardContent className="space-y-3">
            {secret ? (
              <>
                <CodeBlock code={secret} title="rs_live key (shown once)" />
                <p className="text-sm text-muted-foreground">
                  We only keep a hash of it. If you lose it, revoke it and create a new one.
                </p>
              </>
            ) : (
              <p className="text-sm text-muted-foreground">One key per machine or pipeline makes revoking easy.</p>
            )}
          </CardContent>
          <CardFooter className="gap-2">
            <Button variant="ghost" onClick={() => setStep(1)}>
              Back
            </Button>
            {secret ? (
              <Button onClick={() => setStep(3)}>I copied it</Button>
            ) : (
              <Button disabled={busy} onClick={() => run(() => createKey("first-key"), (k) => setSecret(k.secret))}>
                {busy && <Loader2 className="animate-spin" />} Create key
              </Button>
            )}
          </CardFooter>
        </Card>
      )}

      {step === 3 && (
        <Card>
          <CardHeader>
            <CardTitle>Connect your agent</CardTitle>
            <CardDescription>Copy the configuration for your tool. Your new key is already filled in.</CardDescription>
          </CardHeader>
          <CardContent>
            <IntegrationTabs hosted apiKey={secret ?? undefined} />
          </CardContent>
          <CardFooter className="gap-2">
            <Button variant="ghost" onClick={() => setStep(2)}>
              Back
            </Button>
            <Button onClick={() => setStep(4)}>Continue</Button>
          </CardFooter>
        </Card>
      )}

      {step === 4 && (
        <Card>
          <CardHeader>
            <CardTitle>Send a test request</CardTitle>
            <CardDescription>We send a small coding question through the proxy with your key.</CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            <CodeBlock code={curlTest(hostedTarget(secret ?? undefined))} title="or from your terminal" />
            {result && (
              <div className="space-y-2 rounded-lg border border-primary/40 bg-primary/5 p-4 text-sm">
                <p className="flex items-center gap-2 font-medium text-primary">
                  <CircleCheck className="size-4" /> It works
                </p>
                <div className="flex flex-wrap gap-2">
                  <Badge variant="secondary">task: {result.task}</Badge>
                  <Badge variant="secondary">model: {result.model}</Badge>
                  <Badge variant="secondary">{result.latencyMs} ms</Badge>
                  <Badge>{fmtGrams(result.co2SavedG)} CO₂ saved</Badge>
                </div>
                <pre className="overflow-x-auto rounded bg-background p-2 font-mono text-xs">{result.reply}</pre>
              </div>
            )}
          </CardContent>
          <CardFooter className="gap-2">
            <Button variant="ghost" onClick={() => setStep(3)}>
              Back
            </Button>
            {result ? (
              <Button asChild>
                <Link href="/">Open my dashboard</Link>
              </Button>
            ) : (
              <Button disabled={busy} onClick={() => run(sendTestRequest, setResult)}>
                {busy && <Loader2 className="animate-spin" />} Send test request
              </Button>
            )}
          </CardFooter>
        </Card>
      )}
    </div>
  );
}
