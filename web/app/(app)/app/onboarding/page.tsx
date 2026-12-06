import type { Metadata } from "next";
import Link from "next/link";
import { OnboardingWizard } from "@/components/dashboard/onboarding-wizard";
import { Logo } from "@/components/logo";

export const metadata: Metadata = { title: "Get started" };

export default function OnboardingPage() {
  return (
    <div className="min-h-screen bg-muted/40 px-4 py-10">
      <div className="mx-auto max-w-3xl space-y-8">
        <div className="flex items-center justify-between">
          <Logo />
          <Link href="/" className="text-sm text-muted-foreground hover:underline">
            Skip for now
          </Link>
        </div>
        <div className="space-y-1">
          <h1 className="text-2xl font-semibold tracking-tight">Set up RightSize in five minutes</h1>
          <p className="text-sm text-muted-foreground">Five short steps, from your organization to your first routed request.</p>
        </div>
        <OnboardingWizard />
      </div>
    </div>
  );
}
