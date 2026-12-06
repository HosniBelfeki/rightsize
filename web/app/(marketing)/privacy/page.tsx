import type { Metadata } from "next";
import { LegalPage } from "@/components/marketing/legal";

export const metadata: Metadata = { title: "Privacy" };

export default function PrivacyPage() {
  return (
    <LegalPage
      title="Privacy policy"
      updated="December 6, 2026"
      sections={[
        {
          heading: "We never store your prompts",
          body: [
            "The proxy reads a request only to choose a model, then forwards it to your provider. The text of your prompts and of the answers is never written to our database, our logs or our backups.",
          ],
        },
        {
          heading: "What we store for hosted plans",
          body: [
            "Account data: your email address and name, from Supabase Auth, and your organization and its members.",
            "Request metadata: time, API key name, client (for example Claude Code), API format, detected task and difficulty, chosen and reference model, status, latency, token counts, cost, carbon, energy and water estimates, and fallbacks.",
            "Your Vercel AI Gateway key, encrypted with AES-GCM. It is decrypted only in memory to forward your requests and is never shown again in full.",
            "Plan requests you send us by WhatsApp, so an administrator can activate your plan.",
          ],
        },
        {
          heading: "The local plan",
          body: [
            "When you run RightSize on your own machine, nothing is sent to us. Logs are written to a SQLite file on your machine (~/.rightsize/usage.db) and your key stays in your .env file.",
          ],
        },
        {
          heading: "Retention and deletion",
          body: [
            "Request metadata is kept for the retention period of your plan (30 days on Pro, 90 days on Team, up to one year on Enterprise), then deleted. You can delete your organization at any time; its data is removed within 30 days, including from backups.",
          ],
        },
        {
          heading: "Processors",
          body: [
            "Supabase (authentication and database, EU region), our API host (EU region), and Vercel (web hosting, and the AI Gateway that forwards your requests with your own key).",
          ],
        },
        {
          heading: "Contact",
          body: ["Questions about your data: write to us on WhatsApp or open an issue on our GitHub repository."],
        },
      ]}
    />
  );
}
