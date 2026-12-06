import { Accordion, AccordionContent, AccordionItem, AccordionTrigger } from "@/components/ui/accordion";

export const FAQ = [
  {
    q: "Do you store my prompts?",
    a: "No. The proxy reads a prompt only to pick a model, then forwards it. We log metadata (time, task, chosen model, tokens, cost, latency, footprint) and never the text of a prompt or an answer.",
  },
  {
    q: "Who pays for the model tokens?",
    a: "You do, with your own Vercel AI Gateway key (BYOK). On the hosted plans the key is stored encrypted (AES-GCM) and is never shown again in full. The subscription pays for the hosted proxy, dashboard, team features and support; we do not resell tokens.",
  },
  {
    q: "What is the difference between Local and the hosted plans?",
    a: "Same routing engine. Local runs on your machine with a local dashboard and logs in SQLite, no account needed. Hosted runs on our servers at api.<domain>, with a cloud dashboard, team roles, long log history and PDF reports.",
  },
  {
    q: "Will the answers get worse?",
    a: "Each request has a quality floor: the chosen model must reach a share of the best model's benchmark score for that task (80% for easy, 90% for medium, 95% for hard requests by default). In our 29-week backtest, RightSize kept 94.7% of the quality with zero decisions below the floor.",
  },
  {
    q: "Which tools work with it?",
    a: "Anything that speaks the OpenAI or Anthropic API: Claude Code, OpenCode, Cursor, the OpenAI and Anthropic SDKs, LangChain and more. You change the base URL and set the model to rightsize/auto.",
  },
  {
    q: "What happens if a model fails?",
    a: "The proxy retries the next greenest model above your floor (for example after a 429, 5xx or 410 Gone) and records the fallback in the log.",
  },
  {
    q: "How do I pay?",
    a: "Pick a plan and the button opens WhatsApp with the plan filled in. We confirm the payment method with you and activate the plan by hand, usually the same day. A new hosted account gets 200 trial requests meanwhile.",
  },
  {
    q: "Where do the footprint numbers come from?",
    a: "From a dataset of daily snapshots of 82 commercial models from 8 providers, with benchmark scores, speed, and estimated energy, carbon and water per query. Our DriftGuard model adds a P90 risk bound so plans stay reliable as footprints drift.",
  },
];

export function FaqList({ limit }: { limit?: number }) {
  const items = limit ? FAQ.slice(0, limit) : FAQ;
  return (
    <Accordion type="single" collapsible className="w-full">
      {items.map((f, i) => (
        <AccordionItem key={f.q} value={`item-${i}`}>
          <AccordionTrigger className="text-left">{f.q}</AccordionTrigger>
          <AccordionContent className="text-muted-foreground">{f.a}</AccordionContent>
        </AccordionItem>
      ))}
    </Accordion>
  );
}
