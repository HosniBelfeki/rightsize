"use client";

import {
  BarChart3,
  CreditCard,
  ExternalLink,
  FileText,
  KeyRound,
  LayoutDashboard,
  LogOut,
  Menu,
  Plug,
  ScrollText,
  ShieldCheck,
  SlidersHorizontal,
  Users,
} from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useState } from "react";
import { Logo } from "@/components/logo";
import { Avatar, AvatarFallback } from "@/components/ui/avatar";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { Sheet, SheetContent, SheetTitle, SheetTrigger } from "@/components/ui/sheet";
import { getMe, getOrg } from "@/lib/api";
import { USE_MOCKS, siteUrl } from "@/lib/config";
import { useApi } from "@/lib/use-api";
import { cn } from "@/lib/utils";

const NAV = [
  { href: "/", label: "Overview", icon: LayoutDashboard },
  { href: "/logs", label: "Logs", icon: ScrollText },
  { href: "/keys", label: "API keys", icon: KeyRound },
  { href: "/integrations", label: "Integrations", icon: Plug },
  { href: "/policy", label: "Routing policy", icon: SlidersHorizontal },
  { href: "/team", label: "Team", icon: Users },
  { href: "/subscription", label: "Subscription", icon: CreditCard },
  { href: "/reports", label: "Reports", icon: FileText },
];

/** The rewrite keeps the internal /app prefix out of the browser URL, but strip it just in case. */
function normalize(pathname: string): string {
  const p = pathname.replace(/^\/app(?=\/|$)/, "");
  return p === "" ? "/" : p;
}

function NavLinks({ isAdmin, onNavigate }: { isAdmin: boolean; onNavigate?: () => void }) {
  const pathname = normalize(usePathname());
  const items = isAdmin ? [...NAV, { href: "/admin", label: "Admin", icon: ShieldCheck }] : NAV;
  return (
    <nav className="flex flex-col gap-0.5">
      {items.map((item) => {
        const active = item.href === "/" ? pathname === "/" : pathname.startsWith(item.href);
        return (
          <Link
            key={item.href}
            href={item.href}
            onClick={onNavigate}
            className={cn(
              "flex items-center gap-2.5 rounded-md px-2.5 py-1.5 text-sm transition-colors",
              active ? "bg-primary/10 font-medium text-primary" : "text-muted-foreground hover:bg-muted hover:text-foreground",
            )}
          >
            <item.icon className="size-4" />
            {item.label}
          </Link>
        );
      })}
    </nav>
  );
}

export function DashboardShell({ children }: { children: React.ReactNode }) {
  const { data: me } = useApi(getMe, "me");
  const { data: org } = useApi(getOrg, "org");
  const [open, setOpen] = useState(false);
  const isAdmin = me?.isSuperadmin ?? false;

  return (
    <div className="flex min-h-screen">
      <aside className="sticky top-0 hidden h-screen w-60 shrink-0 flex-col gap-6 border-r bg-sidebar p-4 md:flex">
        <Link href="/">
          <Logo />
        </Link>
        <NavLinks isAdmin={isAdmin} />
        <div className="mt-auto space-y-2 rounded-lg border bg-background p-3 text-xs">
          <p className="flex items-center gap-1.5 font-medium">
            <BarChart3 className="size-3.5 text-primary" /> Prompts are never stored
          </p>
          <p className="text-muted-foreground">We log metadata only: model, tokens, cost and footprint.</p>
        </div>
      </aside>
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-30 flex h-14 items-center gap-3 border-b bg-background/90 px-4 backdrop-blur">
          <Sheet open={open} onOpenChange={setOpen}>
            <SheetTrigger asChild>
              <Button variant="ghost" size="icon" className="md:hidden" aria-label="Open menu">
                <Menu />
              </Button>
            </SheetTrigger>
            <SheetContent side="left" className="w-64 p-4">
              <SheetTitle>
                <Logo />
              </SheetTitle>
              <NavLinks isAdmin={isAdmin} onNavigate={() => setOpen(false)} />
            </SheetContent>
          </Sheet>
          <div className="flex min-w-0 items-center gap-2">
            <span className="truncate font-medium">{org?.name ?? "…"}</span>
            {org && (
              <Badge variant="secondary" className="capitalize">
                {org.plan}
              </Badge>
            )}
            {USE_MOCKS && (
              <Badge variant="outline" className="hidden sm:inline-flex">
                Demo data
              </Badge>
            )}
          </div>
          <div className="ml-auto flex items-center gap-2">
            <Button asChild variant="ghost" size="sm" className="hidden sm:inline-flex">
              <a href={siteUrl("/download")}>
                Docs <ExternalLink />
              </a>
            </Button>
            <DropdownMenu>
              <DropdownMenuTrigger asChild>
                <Button variant="ghost" size="icon" className="rounded-full" aria-label="Account menu">
                  <Avatar className="size-8">
                    <AvatarFallback>{me?.name?.[0] ?? "?"}</AvatarFallback>
                  </Avatar>
                </Button>
              </DropdownMenuTrigger>
              <DropdownMenuContent align="end" className="w-56">
                <DropdownMenuLabel>
                  <p className="font-medium">{me?.name}</p>
                  <p className="text-xs font-normal text-muted-foreground">{me?.email}</p>
                </DropdownMenuLabel>
                <DropdownMenuSeparator />
                <DropdownMenuItem asChild>
                  <Link href="/onboarding">Setup guide</Link>
                </DropdownMenuItem>
                <DropdownMenuItem asChild>
                  <a href={siteUrl("/")}>Website</a>
                </DropdownMenuItem>
                <DropdownMenuSeparator />
                <DropdownMenuItem asChild>
                  <Link href="/sign-in">
                    <LogOut /> Sign out
                  </Link>
                </DropdownMenuItem>
              </DropdownMenuContent>
            </DropdownMenu>
          </div>
        </header>
        <main className="mx-auto w-full max-w-6xl flex-1 p-4 md:p-8">{children}</main>
      </div>
    </div>
  );
}

export function PageHeader({ title, description, actions }: { title: string; description?: string; actions?: React.ReactNode }) {
  return (
    <div className="mb-6 flex flex-wrap items-end justify-between gap-4">
      <div className="space-y-1">
        <h1 className="text-2xl font-semibold tracking-tight">{title}</h1>
        {description && <p className="text-sm text-muted-foreground">{description}</p>}
      </div>
      {actions && <div className="flex items-center gap-2">{actions}</div>}
    </div>
  );
}
