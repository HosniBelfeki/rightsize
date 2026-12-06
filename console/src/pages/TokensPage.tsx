import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { CopyButton } from "@/components/CopyButton";
import { Empty, PageHeader, ReadOnlyNote, Section } from "@/components/page";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent } from "@/components/ui/dialog";
import { Input, Label } from "@/components/ui/input";
import { api, errorMessage } from "@/lib/api";
import { fmtDate } from "@/lib/format";
import { READ_ONLY_HINT, useProject } from "@/lib/session";
import type { CreatedToken } from "@/lib/types";
import { cn } from "@/lib/utils";

export function TokensPage() {
  const { project, readOnly } = useProject();
  const qc = useQueryClient();
  const key = ["tokens", project.id];
  const tokens = useQuery({ queryKey: key, queryFn: () => api.tokens(project.id) });
  const [created, setCreated] = useState<CreatedToken | null>(null);
  const revoke = useMutation({
    mutationFn: (id: number) => api.revokeToken(id),
    onSuccess: () => qc.invalidateQueries({ queryKey: key }),
  });

  return (
    <>
      <PageHeader kicker={project.name} title="Access tokens">
        <CreateTokenDialog disabled={readOnly} onCreated={setCreated} />
      </PageHeader>
      <ReadOnlyNote show={readOnly} />

      <Section title="Tokens for this project" aside="A token belongs to one project. Revoked tokens stop working immediately.">
        {tokens.isPending && <div className="ramp h-1 w-40 animate-pulse" />}
        {tokens.error && <p className="text-grade-e">{errorMessage(tokens.error)}</p>}
        {tokens.data && tokens.data.length === 0 && <Empty>No tokens yet. Create one to call the Proxy.</Empty>}
        {tokens.data && tokens.data.length > 0 && (
          <table className="w-full border-collapse text-sm">
            <thead>
              <tr className="border-b border-ink text-left">
                <th className="label py-2 font-semibold">Name</th>
                <th className="label py-2 font-semibold">Token</th>
                <th className="label py-2 font-semibold">Created</th>
                <th className="label py-2 font-semibold">Last used</th>
                <th className="label py-2 font-semibold">Status</th>
                <th />
              </tr>
            </thead>
            <tbody>
              {tokens.data.map((t) => (
                <tr key={t.id} className={cn("border-b border-rule", t.revoked && "text-muted")}>
                  <td className="py-3 pr-4 font-medium">{t.name}</td>
                  <td className="py-3 pr-4 font-mono">{t.prefix}…</td>
                  <td className="py-3 pr-4 font-mono">{fmtDate(t.created_at)}</td>
                  <td className="py-3 pr-4 font-mono">{fmtDate(t.last_used_at)}</td>
                  <td className="py-3 pr-4">
                    {t.revoked ? (
                      <span className="label line-through">Revoked</span>
                    ) : (
                      <span className="label text-grade-a">● Active</span>
                    )}
                  </td>
                  <td className="py-3 text-right">
                    {!t.revoked && (
                      <Button
                        size="sm"
                        variant="danger"
                        disabled={readOnly || revoke.isPending}
                        title={readOnly ? READ_ONLY_HINT : undefined}
                        onClick={() => {
                          if (confirm(`Revoke "${t.name}"? Clients using it will get 401.`)) revoke.mutate(t.id);
                        }}
                      >
                        Revoke
                      </Button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
        {revoke.error && <p className="mt-3 text-sm text-grade-e">{errorMessage(revoke.error)}</p>}
      </Section>

      <Snippets token={created?.token ?? null} />
    </>
  );
}

function CreateTokenDialog({ disabled, onCreated }: { disabled: boolean; onCreated: (t: CreatedToken) => void }) {
  const { project } = useProject();
  const qc = useQueryClient();
  const [open, setOpen] = useState(false);
  const [name, setName] = useState("");
  const [token, setToken] = useState<CreatedToken | null>(null);
  const create = useMutation({
    mutationFn: (n: string) => api.createToken(project.id, n),
    onSuccess: (t) => {
      setToken(t);
      onCreated(t);
      qc.invalidateQueries({ queryKey: ["tokens", project.id] });
    },
  });
  const close = (o: boolean) => {
    setOpen(o);
    if (!o) {
      setToken(null);
      setName("");
      create.reset();
    }
  };
  const submit = (e: FormEvent) => {
    e.preventDefault();
    if (name.trim()) create.mutate(name.trim());
  };

  return (
    <Dialog open={open} onOpenChange={close}>
      <Button disabled={disabled} title={disabled ? READ_ONLY_HINT : undefined} onClick={() => setOpen(true)}>
        + New token
      </Button>
      {token ? (
        <DialogContent title="Token created" description={`For project “${project.name}”.`}>
          <div className="border border-ink bg-white/70 p-4">
            <p className="break-all font-mono text-base">{token.token}</p>
          </div>
          <p className="mt-4 flex gap-3 border-l-4 border-grade-d bg-grade-d/10 py-2 pl-3 pr-2 text-sm">
            <span className="font-semibold">Copy it now.</span> This is the only time the full token is shown. We store only its hash.
          </p>
          <div className="mt-6 flex justify-end gap-2">
            <CopyButton text={token.token} label="Copy token" variant="solid" />
            <Button variant="outline" size="sm" onClick={() => close(false)}>
              Done
            </Button>
          </div>
        </DialogContent>
      ) : (
        <DialogContent title="New access token" description="Clients present it as a Bearer token to the Proxy.">
          <form onSubmit={submit} className="space-y-5">
            <div>
              <Label htmlFor="tname">Name</Label>
              <Input id="tname" autoFocus value={name} onChange={(e) => setName(e.target.value)} placeholder="e.g. laptop, ci, prod-worker" maxLength={60} />
            </div>
            {create.error && <p className="text-sm text-grade-e">{errorMessage(create.error)}</p>}
            <div className="flex justify-end gap-2">
              <Button type="button" variant="ghost" onClick={() => close(false)}>
                Cancel
              </Button>
              <Button type="submit" disabled={!name.trim() || create.isPending}>
                {create.isPending ? "Creating…" : "Create token"}
              </Button>
            </div>
          </form>
        </DialogContent>
      )}
    </Dialog>
  );
}

type Tab = "python" | "curl" | "opencode";

function Snippets({ token }: { token: string | null }) {
  const [tab, setTab] = useState<Tab>("python");
  const base = `${window.location.origin}/v1`;
  const tok = token ?? "rs_YOUR_ACCESS_TOKEN";
  const code: Record<Tab, string> = {
    python: `from openai import OpenAI

client = OpenAI(
    base_url="${base}",
    api_key="${tok}",
)
reply = client.chat.completions.create(
    model="rightsize/auto",
    messages=[{"role": "user", "content": "Fix the off-by-one error in this loop"}],
)
print(reply.choices[0].message.content)
print(reply.model_extra.get("rightsize"))  # the routing decision`,
    curl: `curl ${base}/chat/completions \\
  -H "Authorization: Bearer ${tok}" \\
  -H "Content-Type: application/json" \\
  -d '{
    "model": "rightsize/auto",
    "messages": [{"role": "user", "content": "Fix the off-by-one error in this loop"}]
  }'`,
    opencode: `// opencode.jsonc — then run \`opencode\` and pick a RightSize model with /models
{
  "$schema": "https://opencode.ai/config.json",
  "model": "rightsize/auto",
  "providers": {
    "rightsize": {
      "name": "RightSize",
      "package": "@opencode/ai/providers/openai-compatible",
      "settings": {
        "baseURL": "${base}",
        "apiKey": "${tok}"
      },
      "models": {
        "auto": {
          "modelID": "rightsize/auto",
          "name": "RightSize auto",
          "capabilities": { "tools": true, "input": ["text"], "output": ["text"] },
          "limit": { "context": 128000, "output": 16000 }
        }
      }
    }
  }
}`,
  };
  const labels: Record<Tab, string> = { python: "OpenAI Python SDK", curl: "curl", opencode: "OpenCode" };
  return (
    <Section title="Connect a client" aside={<span>Base URL <span className="font-mono text-ink">{base}</span> · model <span className="font-mono text-ink">rightsize/auto</span></span>}>
      <div className="border border-ink">
        <div className="flex items-stretch border-b border-ink" role="tablist">
          {(Object.keys(labels) as Tab[]).map((t) => (
            <button
              key={t}
              role="tab"
              aria-selected={tab === t}
              onClick={() => setTab(t)}
              className={cn("border-r border-ink px-4 py-2.5 text-sm font-medium cursor-pointer", tab === t ? "bg-ink text-paper" : "hover:bg-paper-2")}
            >
              {labels[t]}
            </button>
          ))}
          <div className="ml-auto flex items-center px-3">
            <CopyButton text={code[tab]} />
          </div>
        </div>
        <pre className="overflow-x-auto bg-[#1b2620] p-5 font-mono text-[0.85rem] leading-relaxed text-[#E9E6DA]">
          <code>{code[tab]}</code>
        </pre>
      </div>
      <p className="mt-3 text-sm text-muted">
        {token ? "The snippets include the token you just created." : "Replace rs_YOUR_ACCESS_TOKEN with one of your tokens."} Any OpenAI-compatible client works: change the base URL and the model name.
      </p>
    </Section>
  );
}
