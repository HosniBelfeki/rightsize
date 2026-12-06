import type { Metadata } from "next";
import { LegalPage } from "@/components/marketing/legal";

export const metadata: Metadata = { title: "Terms" };

export default function TermsPage() {
  return (
    <LegalPage
      title="Terms of service"
      updated="December 6, 2026"
      sections={[
        {
          heading: "The service",
          body: [
            "RightSize routes AI requests to the lowest-footprint model that meets your quality settings. The local plan is open-source software you run yourself. The hosted plans give you access to our proxy, dashboard and team features.",
          ],
        },
        {
          heading: "Your provider key and token costs",
          body: [
            "You bring your own Vercel AI Gateway key. Model usage is billed by your provider to you. You are responsible for the requests sent with your RightSize API keys; keep them secret and revoke any key you think has leaked.",
          ],
        },
        {
          heading: "Plans and payment",
          body: [
            "Hosted plans are requested through WhatsApp and activated by hand after payment. A plan runs until its expiry date. A new account receives 200 trial requests. Above the monthly quota or your budget cap, requests are refused with HTTP 402 or 429 until the next period or an upgrade.",
          ],
        },
        {
          heading: "Footprint estimates",
          body: [
            "Carbon, energy and water figures are estimates based on public benchmark and footprint data. They are suitable for internal reporting and decisions, not as certified measurements.",
          ],
        },
        {
          heading: "Acceptable use",
          body: [
            "Do not use the service to break the law, to attack it or other systems, or in breach of your model providers' policies. We may suspend an organization that does.",
          ],
        },
        {
          heading: "Liability",
          body: [
            "The service is provided as is. Our liability is limited to the amount you paid in the three months before a claim.",
          ],
        },
      ]}
    />
  );
}
