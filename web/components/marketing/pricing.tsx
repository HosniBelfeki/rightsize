import { Check } from "lucide-react";
import Link from "next/link";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardFooter, CardHeader, CardTitle } from "@/components/ui/card";
import { TRIAL_REQUESTS, whatsappLink } from "@/lib/config";
import { cn } from "@/lib/utils";

interface Tier {
  name: string;
  price: string;
  period?: string;
  description: string;
  features: string[];
  cta: string;
  href: string;
  external: boolean;
  highlight?: boolean;
}

const TIERS: Tier[] = [
  {
    name: "Local",
    price: "Free",
    description: "Run the proxy on your own machine. No account.",
    features: [
      "pip install or Docker",
      "Local dashboard on 127.0.0.1:8787",
      "Logs stay on your machine (SQLite)",
      "Your own AI Gateway key",
      "Open source",
    ],
    cta: "Download",
    href: "/download",
    external: false,
  },
  {
    name: "Pro",
    price: "$19",
    period: "/ month",
    description: "Hosted proxy for one developer or a small team.",
    features: [
      "Always-on proxy at api.rightsize",
      "50,000 requests / month",
      "3 seats, 30-day log history",
      "Cloud dashboard and CO₂ reports",
      `Starts with a ${TRIAL_REQUESTS}-request trial`,
    ],
    cta: "Get Pro on WhatsApp",
    href: whatsappLink("Pro"),
    external: true,
    highlight: true,
  },
  {
    name: "Team",
    price: "$79",
    period: "/ month",
    description: "Shared routing policy for an engineering team.",
    features: [
      "250,000 requests / month",
      "15 seats, roles and invitations",
      "90-day log history",
      "Monthly PDF footprint reports",
      "Budget caps per organization",
    ],
    cta: "Get Team on WhatsApp",
    href: whatsappLink("Team"),
    external: true,
  },
  {
    name: "Enterprise",
    price: "Custom",
    description: "Volume, retention and support that fit your company.",
    features: [
      "Unlimited requests and seats",
      "1-year retention, audit log",
      "EU AI Act footprint documentation",
      "Dedicated region and SLA",
      "Priority support",
    ],
    cta: "Contact us on WhatsApp",
    href: whatsappLink("Enterprise"),
    external: true,
  },
];

export function Pricing() {
  return (
    <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-4">
      {TIERS.map((t) => (
        <Card key={t.name} className={cn("flex flex-col", t.highlight && "border-primary ring-2 ring-primary/20")}>
          <CardHeader>
            <div className="flex items-center justify-between">
              <CardTitle>{t.name}</CardTitle>
              {t.highlight && <Badge>Popular</Badge>}
            </div>
            <CardDescription>{t.description}</CardDescription>
          </CardHeader>
          <CardContent className="flex-1 space-y-4">
            <p>
              <span className="text-3xl font-semibold">{t.price}</span>
              {t.period && <span className="text-sm text-muted-foreground"> {t.period}</span>}
            </p>
            <ul className="space-y-2 text-sm">
              {t.features.map((f) => (
                <li key={f} className="flex gap-2">
                  <Check className="mt-0.5 size-4 shrink-0 text-primary" />
                  {f}
                </li>
              ))}
            </ul>
          </CardContent>
          <CardFooter>
            <Button asChild className="w-full" variant={t.highlight ? "default" : "outline"}>
              {t.external ? (
                <a href={t.href} target="_blank" rel="noopener noreferrer">
                  {t.cta}
                </a>
              ) : (
                <Link href={t.href}>{t.cta}</Link>
              )}
            </Button>
          </CardFooter>
        </Card>
      ))}
    </div>
  );
}

export const PRICING_NOTE =
  "No card online: the button opens WhatsApp with the plan filled in, and we activate it by hand after payment. On every plan you bring your own Vercel AI Gateway key and pay model tokens to your provider directly.";
