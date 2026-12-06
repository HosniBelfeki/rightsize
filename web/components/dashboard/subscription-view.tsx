"use client";

import { Check, MessageCircle } from "lucide-react";
import { PageHeader } from "@/components/dashboard/shell";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardFooter, CardHeader, CardTitle } from "@/components/ui/card";
import { Progress } from "@/components/ui/progress";
import { getOrg, getSubscription, requestPlan } from "@/lib/api";
import { whatsappLink } from "@/lib/config";
import { fmtDate, fmtInt, fmtPct } from "@/lib/format";
import { PLANS } from "@/lib/mock-data";
import type { PlanId } from "@/lib/types";
import { useApi } from "@/lib/use-api";

const UPGRADES: PlanId[] = ["pro", "team", "enterprise"];

function Usage({ label, used, quota }: { label: string; used: number; quota: number | null }) {
  const share = quota ? Math.min(1, used / quota) : 0;
  return (
    <div className="space-y-1.5">
      <div className="flex justify-between text-sm">
        <span>{label}</span>
        <span className="text-muted-foreground tabular-nums">
          {fmtInt(used)} / {quota ? fmtInt(quota) : "unlimited"}
          {quota ? ` (${fmtPct(share, 0)})` : ""}
        </span>
      </div>
      <Progress value={share * 100} />
    </div>
  );
}

export function SubscriptionView() {
  const { data: sub } = useApi(getSubscription, "subscription");
  const { data: org } = useApi(getOrg, "org");

  function upgrade(plan: PlanId) {
    // Record the request first so the admin sees it in the queue, then open WhatsApp.
    void requestPlan(plan);
    window.open(whatsappLink(PLANS[plan].name, org ? `${org.name} (${org.slug})` : undefined), "_blank", "noopener,noreferrer");
  }

  return (
    <>
      <PageHeader title="Subscription" description="Your plan, this month's usage, and how to upgrade." />
      {sub && (
        <Card className="mb-6">
          <CardHeader>
            <div className="flex flex-wrap items-center gap-2">
              <CardTitle className="text-xl">{sub.plan.name} plan</CardTitle>
              <Badge variant={sub.status === "active" ? "secondary" : "outline"} className="capitalize">
                {sub.status}
              </Badge>
            </div>
            <CardDescription>
              {sub.plan.priceLabel}
              {sub.expiresAt ? ` · active until ${fmtDate(sub.expiresAt)}` : ""} · billing period {fmtDate(sub.periodStart)} to{" "}
              {fmtDate(sub.periodEnd)}
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            <Usage label="Requests this month" used={sub.requestsUsed} quota={sub.plan.requestsPerMonth} />
            <Usage label="Seats" used={sub.seatsUsed} quota={sub.plan.seats} />
            <p className="text-xs text-muted-foreground">
              Log history: {sub.plan.retentionDays} days. Above the quota, requests get HTTP 429 until the next period.
              Model tokens are billed to your own AI Gateway key.
            </p>
          </CardContent>
        </Card>
      )}

      <h2 className="mb-3 text-lg font-semibold">Change plan</h2>
      <div className="grid gap-4 md:grid-cols-3">
        {UPGRADES.map((id) => {
          const p = PLANS[id];
          const current = sub?.plan.id === id;
          return (
            <Card key={id} className={current ? "border-primary ring-2 ring-primary/20" : undefined}>
              <CardHeader>
                <CardTitle>{p.name}</CardTitle>
                <CardDescription>{p.priceLabel}</CardDescription>
              </CardHeader>
              <CardContent>
                <ul className="space-y-1.5 text-sm">
                  <li className="flex gap-2">
                    <Check className="size-4 text-primary" />
                    {p.requestsPerMonth ? `${fmtInt(p.requestsPerMonth)} requests / month` : "Unlimited requests"}
                  </li>
                  <li className="flex gap-2">
                    <Check className="size-4 text-primary" />
                    {p.seats ? `${p.seats} seats` : "Unlimited seats"}
                  </li>
                  <li className="flex gap-2">
                    <Check className="size-4 text-primary" />
                    {p.retentionDays}-day log history
                  </li>
                </ul>
              </CardContent>
              <CardFooter>
                <Button className="w-full" variant={current ? "outline" : "default"} disabled={current} onClick={() => upgrade(id)}>
                  {current ? (
                    "Current plan"
                  ) : (
                    <>
                      <MessageCircle /> {id === "enterprise" ? "Contact us" : `Switch to ${p.name}`}
                    </>
                  )}
                </Button>
              </CardFooter>
            </Card>
          );
        })}
      </div>
      <p className="mt-4 text-sm text-muted-foreground">
        There is no online payment. The button opens WhatsApp with your plan and organization filled in; we confirm
        payment with you and activate the plan by hand, usually the same day.
      </p>
    </>
  );
}
