import Link from "next/link";
import { Logo } from "@/components/logo";
import { siteUrl } from "@/lib/config";

export default function AuthLayout({ children }: { children: React.ReactNode }) {
  return (
    <div className="flex min-h-screen flex-col items-center bg-muted/40 px-4 py-10">
      <a href={siteUrl("/")} className="mb-8">
        <Logo />
      </a>
      <div className="w-full max-w-md flex-1">{children}</div>
      <p className="mt-8 text-xs text-muted-foreground">
        <a href={siteUrl("/privacy")} className="hover:underline">
          Privacy
        </a>{" "}
        ·{" "}
        <a href={siteUrl("/terms")} className="hover:underline">
          Terms
        </a>{" "}
        · <Link href="/">Dashboard</Link>
      </p>
    </div>
  );
}
