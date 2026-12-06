import type { Metadata } from "next";
import { PolicyView } from "@/components/dashboard/policy-view";

export const metadata: Metadata = { title: "Routing policy" };

export default function Page() {
  return <PolicyView />;
}
