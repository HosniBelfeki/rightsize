import type { Metadata } from "next";
import { SubscriptionView } from "@/components/dashboard/subscription-view";

export const metadata: Metadata = { title: "Subscription" };

export default function Page() {
  return <SubscriptionView />;
}
