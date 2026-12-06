import type { Metadata } from "next";
import { CodeBlock } from "@/components/code-block";
import { IntegrationTabs } from "@/components/marketing/integration-tabs";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";

export const metadata: Metadata = { title: "Download" };

const PIP = `pip install rightsize
rightsize init      # asks for your Vercel AI Gateway key, writes .env and your agent config
rightsize serve     # proxy + dashboard on http://127.0.0.1:8787`;

const DOCKER = `# .env must contain AI_GATEWAY_API_KEY=...
docker run -d --name rightsize -p 8787:8787 --env-file .env ghcr.io/hosnibelfeki/rightsize:latest`;

const OS_GUIDES = [
  {
    id: "windows",
    label: "Windows",
    steps: [
      "Install Python 3.12 from python.org (tick \"Add python.exe to PATH\").",
      "Open PowerShell and create a virtual environment.",
      "Install RightSize, run the setup, then start the proxy.",
    ],
    code: `py -3.12 -m venv $HOME\\.rightsize-venv
$HOME\\.rightsize-venv\\Scripts\\Activate.ps1
pip install rightsize
rightsize init
rightsize serve`,
  },
  {
    id: "macos",
    label: "macOS",
    steps: [
      "Install Python 3.12 (brew install python@3.12).",
      "Create a virtual environment in your home folder.",
      "Install RightSize, run the setup, then start the proxy.",
    ],
    code: `python3.12 -m venv ~/.rightsize-venv
source ~/.rightsize-venv/bin/activate
pip install rightsize
rightsize init
rightsize serve`,
  },
  {
    id: "linux",
    label: "Linux",
    steps: [
      "Install Python 3.12 and venv (sudo apt install python3.12 python3.12-venv on Debian/Ubuntu).",
      "Create a virtual environment.",
      "Install RightSize, run the setup, then start the proxy. Use Docker if you want it as a service.",
    ],
    code: `python3.12 -m venv ~/.rightsize-venv
source ~/.rightsize-venv/bin/activate
pip install rightsize
rightsize init
rightsize serve`,
  },
];

export default function DownloadPage() {
  return (
    <div className="mx-auto max-w-4xl space-y-12 px-4 py-16">
      <div className="space-y-3">
        <Badge variant="secondary">Local plan · free · no account</Badge>
        <h1 className="text-4xl font-semibold tracking-tight">Run RightSize on your machine</h1>
        <p className="text-lg text-muted-foreground">
          The proxy runs on <code>127.0.0.1:8787</code> with a local dashboard. Your logs stay in a SQLite file on your
          machine and your prompts are never written anywhere. You only need a{" "}
          <a href="https://vercel.com/ai-gateway" className="underline underline-offset-4">
            Vercel AI Gateway
          </a>{" "}
          key.
        </p>
      </div>

      <div className="grid gap-4 md:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>pip</CardTitle>
            <CardDescription>Python 3.11 or newer.</CardDescription>
          </CardHeader>
          <CardContent>
            <CodeBlock code={PIP} title="terminal" />
          </CardContent>
        </Card>
        <Card>
          <CardHeader>
            <CardTitle>Docker</CardTitle>
            <CardDescription>Any system with Docker.</CardDescription>
          </CardHeader>
          <CardContent>
            <CodeBlock code={DOCKER} title="terminal" />
          </CardContent>
        </Card>
      </div>

      <section className="space-y-4">
        <h2 className="text-2xl font-semibold tracking-tight">Step by step</h2>
        <Tabs defaultValue="windows">
          <TabsList>
            {OS_GUIDES.map((g) => (
              <TabsTrigger key={g.id} value={g.id}>
                {g.label}
              </TabsTrigger>
            ))}
          </TabsList>
          {OS_GUIDES.map((g) => (
            <TabsContent key={g.id} value={g.id} className="space-y-4">
              <ol className="list-decimal space-y-1 pl-5 text-sm text-muted-foreground">
                {g.steps.map((s) => (
                  <li key={s}>{s}</li>
                ))}
              </ol>
              <CodeBlock code={g.code} title={g.id === "windows" ? "PowerShell" : "terminal"} />
              <p className="text-sm text-muted-foreground">
                Then open <code>http://127.0.0.1:8787/dashboard</code> to see your requests, CO₂, energy and water.
              </p>
            </TabsContent>
          ))}
        </Tabs>
      </section>

      <section className="space-y-4">
        <h2 className="text-2xl font-semibold tracking-tight">Connect your agent</h2>
        <p className="text-sm text-muted-foreground">
          These settings point at your local proxy. The key <code>local</code> is ignored unless you set{" "}
          <code>RIGHTSIZE_PROXY_TOKEN</code>; then use the same token here.
        </p>
        <IntegrationTabs />
      </section>
    </div>
  );
}
