"use client";

import { useState } from "react";
import { toast } from "sonner";
import { PageHeader } from "@/components/dashboard/shell";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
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
import { decidePlanRequest, getMe, listPlanRequests } from "@/lib/api";
import { fmtDate, fmtDateTime } from "@/lib/format";
import type { PlanRequest } from "@/lib/types";
import { useApi } from "@/lib/use-api";

function addOneMonth(iso: string): string {
  const d = new Date(`${iso.slice(0, 10)}T00:00:00Z`);
  d.setUTCMonth(d.getUTCMonth() + 1);
  return d.toISOString().slice(0, 10);
}

export function AdminView() {
  const { data: me } = useApi(getMe, "me");
  const { data: requests, reload } = useApi(listPlanRequests, "plan-requests");
  const [approving, setApproving] = useState<PlanRequest | null>(null);
  const [expires, setExpires] = useState("");

  if (me && !me.isSuperadmin) {
    return <p className="text-sm text-muted-foreground">This page is for RightSize administrators only.</p>;
  }

  const pending = requests?.filter((r) => r.status === "pending").length ?? 0;

  async function decide(r: PlanRequest, approve: boolean, expiresAt?: string) {
    await decidePlanRequest(r.id, approve, expiresAt);
    toast.success(approve ? `${r.orgName} is now on ${r.plan} until ${expiresAt}.` : `Request from ${r.orgName} rejected.`);
    setApproving(null);
    reload();
  }

  return (
    <>
      <PageHeader
        title="Admin"
        description="Plan requests sent through WhatsApp. Approve one after the payment is confirmed."
        actions={<Badge variant={pending ? "default" : "secondary"}>{pending} pending</Badge>}
      />
      <Card className="py-0">
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>Organization</TableHead>
              <TableHead>Plan</TableHead>
              <TableHead>Contact</TableHead>
              <TableHead>Requested</TableHead>
              <TableHead>Status</TableHead>
              <TableHead />
            </TableRow>
          </TableHeader>
          <TableBody>
            {requests?.map((r) => (
              <TableRow key={r.id}>
                <TableCell>
                  <p className="font-medium">{r.orgName}</p>
                  <p className="text-xs text-muted-foreground">{r.orgSlug}</p>
                </TableCell>
                <TableCell className="capitalize">{r.plan}</TableCell>
                <TableCell className="text-muted-foreground">{r.contact}</TableCell>
                <TableCell className="text-muted-foreground">{fmtDateTime(r.requestedAt)}</TableCell>
                <TableCell>
                  {r.status === "pending" && <Badge>Pending</Badge>}
                  {r.status === "approved" && (
                    <Badge variant="secondary">Approved{r.expiresAt ? ` · until ${fmtDate(r.expiresAt)}` : ""}</Badge>
                  )}
                  {r.status === "rejected" && <Badge variant="outline">Rejected</Badge>}
                </TableCell>
                <TableCell className="text-right">
                  {r.status === "pending" && (
                    <div className="flex justify-end gap-1">
                      <Button variant="ghost" size="sm" onClick={() => decide(r, false)}>
                        Reject
                      </Button>
                      <Button
                        size="sm"
                        onClick={() => {
                          setApproving(r);
                          setExpires(addOneMonth(r.requestedAt));
                        }}
                      >
                        Approve
                      </Button>
                    </div>
                  )}
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </Card>
      <Card className="mt-4">
        <CardContent className="text-sm text-muted-foreground">
          Approving sets the organization&apos;s plan and its expiry date, and writes an audit event. The organization
          keeps its trial quota until then.
        </CardContent>
      </Card>

      <Dialog open={approving !== null} onOpenChange={(o) => !o && setApproving(null)}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>
              Activate {approving?.plan} for {approving?.orgName}
            </DialogTitle>
            <DialogDescription>Only approve after the payment is confirmed.</DialogDescription>
          </DialogHeader>
          <div className="space-y-1.5">
            <Label htmlFor="expires">Active until</Label>
            <Input id="expires" type="date" value={expires} onChange={(e) => setExpires(e.target.value)} />
          </div>
          <DialogFooter>
            <Button variant="outline" onClick={() => setApproving(null)}>
              Cancel
            </Button>
            <Button disabled={!expires} onClick={() => approving && decide(approving, true, expires)}>
              Activate plan
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </>
  );
}
