"use client";

import { KeyRound, Plus } from "lucide-react";
import Link from "next/link";
import { useState } from "react";
import { toast } from "sonner";
import { CodeBlock } from "@/components/code-block";
import { PageHeader } from "@/components/dashboard/shell";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { createKey, getProviderCredential, listKeys, revokeKey } from "@/lib/api";
import { fmtDate, fmtDateTime } from "@/lib/format";
import type { ApiKey } from "@/lib/types";
import { useApi } from "@/lib/use-api";

export function KeysView() {
  const { data: keys, reload } = useApi(listKeys, "keys");
  const { data: credential } = useApi(getProviderCredential, "credential");
  const [creating, setCreating] = useState(false);
  const [name, setName] = useState("");
  const [secret, setSecret] = useState<string | null>(null);
  const [revoking, setRevoking] = useState<ApiKey | null>(null);
  const [busy, setBusy] = useState(false);

  async function create() {
    setBusy(true);
    try {
      const created = await createKey(name.trim());
      setSecret(created.secret);
      reload();
    } finally {
      setBusy(false);
    }
  }

  async function revoke() {
    if (!revoking) return;
    setBusy(true);
    try {
      await revokeKey(revoking.id);
      toast.success(`Key ${revoking.name} revoked. Requests that use it now get 401.`);
      setRevoking(null);
      reload();
    } finally {
      setBusy(false);
    }
  }

  function closeCreate(open: boolean) {
    if (open) return;
    setCreating(false);
    setSecret(null);
    setName("");
  }

  return (
    <>
      <PageHeader
        title="API keys"
        description="Your agents send an rs_live_ key to the RightSize proxy. Keep one key per machine or pipeline."
        actions={
          <Button onClick={() => setCreating(true)}>
            <Plus /> New key
          </Button>
        }
      />

      <Card className="mb-6 flex-row items-center gap-3 px-4">
        <KeyRound className="size-5 text-primary" />
        <div className="flex-1 text-sm">
          <p className="font-medium">Provider key (BYOK)</p>
          <p className="text-muted-foreground">
            {credential
              ? `Vercel AI Gateway key …${credential.last4}, checked ${fmtDate(credential.verifiedAt)}. Stored encrypted.`
              : "No Vercel AI Gateway key yet. Add one in the setup guide."}
          </p>
        </div>
        <Button asChild variant="outline" size="sm">
          <Link href="/onboarding">Replace</Link>
        </Button>
      </Card>

      <Card className="py-0">
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>Name</TableHead>
              <TableHead>Key</TableHead>
              <TableHead>Created</TableHead>
              <TableHead>Last used</TableHead>
              <TableHead>Status</TableHead>
              <TableHead />
            </TableRow>
          </TableHeader>
          <TableBody>
            {keys?.map((k) => (
              <TableRow key={k.id}>
                <TableCell className="font-medium">{k.name}</TableCell>
                <TableCell className="font-mono text-xs">{k.prefix}…</TableCell>
                <TableCell className="text-muted-foreground">{fmtDate(k.createdAt)}</TableCell>
                <TableCell className="text-muted-foreground">{k.lastUsedAt ? fmtDateTime(k.lastUsedAt) : "Never"}</TableCell>
                <TableCell>
                  {k.revokedAt ? <Badge variant="outline">Revoked</Badge> : <Badge variant="secondary">Active</Badge>}
                </TableCell>
                <TableCell className="text-right">
                  {!k.revokedAt && (
                    <Button variant="ghost" size="sm" className="text-destructive" onClick={() => setRevoking(k)}>
                      Revoke
                    </Button>
                  )}
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </Card>

      <Dialog open={creating} onOpenChange={closeCreate}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>{secret ? "Copy your key now" : "Create an API key"}</DialogTitle>
            <DialogDescription>
              {secret
                ? "This is the only time the full key is shown. We keep a hash of it only."
                : "Give it a name that tells you where it is used."}
            </DialogDescription>
          </DialogHeader>
          {secret ? (
            <CodeBlock code={secret} title="rs_live key" />
          ) : (
            <div className="space-y-1.5">
              <Label htmlFor="key-name">Name</Label>
              <Input id="key-name" value={name} onChange={(e) => setName(e.target.value)} placeholder="laptop, ci, cursor…" />
            </div>
          )}
          <DialogFooter>
            {secret ? (
              <Button onClick={() => closeCreate(false)}>Done</Button>
            ) : (
              <Button disabled={busy || !name.trim()} onClick={create}>
                Create key
              </Button>
            )}
          </DialogFooter>
        </DialogContent>
      </Dialog>

      <Dialog open={revoking !== null} onOpenChange={(o) => !o && setRevoking(null)}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Revoke {revoking?.name}?</DialogTitle>
            <DialogDescription>
              Agents that use {revoking?.prefix}… stop working at once. This cannot be undone.
            </DialogDescription>
          </DialogHeader>
          <DialogFooter>
            <Button variant="outline" onClick={() => setRevoking(null)}>
              Cancel
            </Button>
            <Button variant="destructive" disabled={busy} onClick={revoke}>
              Revoke key
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </>
  );
}
