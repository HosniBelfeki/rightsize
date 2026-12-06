import Link from "next/link";
import { Logo } from "@/components/logo";
import { Button } from "@/components/ui/button";
import { appUrl } from "@/lib/config";

const NAV = [
  { href: "/#how", label: "How it works" },
  { href: "/#results", label: "Results" },
  { href: "/#integrations", label: "Integrations" },
  { href: "/#pricing", label: "Pricing" },
  { href: "/download", label: "Download" },
  { href: "/faq", label: "FAQ" },
];

export default function MarketingLayout({ children }: LayoutProps<"/">) {
  return (
    <div className="flex min-h-screen flex-col">
      <header className="sticky top-0 z-40 border-b bg-background/85 backdrop-blur">
        <div className="mx-auto flex h-14 max-w-6xl items-center gap-6 px-4">
          <Link href="/" aria-label="RightSize home">
            <Logo />
          </Link>
          <nav className="hidden items-center gap-5 text-sm text-muted-foreground md:flex">
            {NAV.map((n) => (
              <Link key={n.href} href={n.href} className="hover:text-foreground">
                {n.label}
              </Link>
            ))}
          </nav>
          <div className="ml-auto flex items-center gap-2">
            <Button asChild variant="ghost" size="sm">
              <a href={appUrl("/sign-in")}>Sign in</a>
            </Button>
            <Button asChild size="sm">
              <a href={appUrl("/sign-up")}>Start free trial</a>
            </Button>
          </div>
        </div>
      </header>
      <main className="flex-1">{children}</main>
      <footer className="border-t bg-muted/40">
        <div className="mx-auto grid max-w-6xl gap-8 px-4 py-10 text-sm sm:grid-cols-4">
          <div className="space-y-2 sm:col-span-2">
            <Logo />
            <p className="max-w-sm text-muted-foreground">
              Every AI request, routed to the lowest-carbon model that still meets your quality floor. Your prompts are
              never stored.
            </p>
          </div>
          <div className="space-y-2">
            <p className="font-medium">Product</p>
            <ul className="space-y-1 text-muted-foreground">
              <li><Link href="/download" className="hover:text-foreground">Download (free)</Link></li>
              <li><Link href="/#pricing" className="hover:text-foreground">Hosted plans</Link></li>
              <li><Link href="/faq" className="hover:text-foreground">FAQ</Link></li>
              <li><a href={appUrl("/")} className="hover:text-foreground">Dashboard</a></li>
            </ul>
          </div>
          <div className="space-y-2">
            <p className="font-medium">Legal</p>
            <ul className="space-y-1 text-muted-foreground">
              <li><Link href="/privacy" className="hover:text-foreground">Privacy</Link></li>
              <li><Link href="/terms" className="hover:text-foreground">Terms</Link></li>
              <li>
                <a href="https://github.com/HosniBelfeki/rightsize" className="hover:text-foreground">
                  GitHub
                </a>
              </li>
            </ul>
          </div>
        </div>
        <p className="pb-8 text-center text-xs text-muted-foreground">© 2026 RightSize. Built in Sfax.</p>
      </footer>
    </div>
  );
}
