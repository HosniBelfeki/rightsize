"use client";

import { UserPlus } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";
import { PageHeader } from "@/components/dashboard/shell";
import { Avatar, AvatarFallback } from "@/components/ui/avatar";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { inviteMember, listMembers, removeMember, updateMemberRole } from "@/lib/api";
import { fmtDate } from "@/lib/format";
import type { Role } from "@/lib/types";
import { useApi } from "@/lib/use-api";

const ROLE_HELP: Record<Role, string> = {
  owner: "Everything, including plan and deleting the organization",
  admin: "Keys, policy, team and reports",
  member: "Dashboard, logs and their own keys",
};

export function TeamView() {
  const { data: members, reload } = useApi(listMembers, "members");
  const [email, setEmail] = useState("");
  const [role, setRole] = useState<Role>("member");
  const [busy, setBusy] = useState(false);

  async function invite(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    try {
      await inviteMember(email.trim(), role);
      toast.success(`Invitation sent to ${email.trim()}.`);
      setEmail("");
      reload();
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <PageHeader title="Team" description="Invite people to your organization and choose what they can do." />
      <Card className="mb-6">
        <CardHeader>
          <CardTitle>Invite a member</CardTitle>
          <CardDescription>They get an email link that expires in 7 days.</CardDescription>
        </CardHeader>
        <CardContent>
          <form onSubmit={invite} className="flex flex-wrap gap-2">
            <Input
              type="email"
              required
              placeholder="name@company.com"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              className="min-w-64 flex-1"
              aria-label="Email"
            />
            <Select value={role} onValueChange={(v) => setRole(v as Role)}>
              <SelectTrigger className="w-32" aria-label="Role">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="member">Member</SelectItem>
                <SelectItem value="admin">Admin</SelectItem>
              </SelectContent>
            </Select>
            <Button type="submit" disabled={busy}>
              <UserPlus /> Invite
            </Button>
          </form>
          <ul className="mt-4 grid gap-1 text-xs text-muted-foreground sm:grid-cols-3">
            {(Object.keys(ROLE_HELP) as Role[]).map((r) => (
              <li key={r}>
                <span className="font-medium capitalize text-foreground">{r}</span>: {ROLE_HELP[r]}
              </li>
            ))}
          </ul>
        </CardContent>
      </Card>

      <Card className="py-0">
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>Member</TableHead>
              <TableHead>Role</TableHead>
              <TableHead>Joined</TableHead>
              <TableHead />
            </TableRow>
          </TableHeader>
          <TableBody>
            {members?.map((m) => (
              <TableRow key={m.id}>
                <TableCell>
                  <div className="flex items-center gap-3">
                    <Avatar className="size-8">
                      <AvatarFallback>{(m.name || m.email)[0].toUpperCase()}</AvatarFallback>
                    </Avatar>
                    <div>
                      <p className="font-medium">{m.name || m.email}</p>
                      {m.name && <p className="text-xs text-muted-foreground">{m.email}</p>}
                    </div>
                  </div>
                </TableCell>
                <TableCell>
                  {m.role === "owner" ? (
                    <Badge>Owner</Badge>
                  ) : (
                    <Select
                      value={m.role}
                      onValueChange={async (v) => {
                        await updateMemberRole(m.id, v as Role);
                        toast.success("Role updated.");
                        reload();
                      }}
                    >
                      <SelectTrigger size="sm" className="w-28" aria-label={`Role of ${m.email}`}>
                        <SelectValue />
                      </SelectTrigger>
                      <SelectContent>
                        <SelectItem value="member">Member</SelectItem>
                        <SelectItem value="admin">Admin</SelectItem>
                      </SelectContent>
                    </Select>
                  )}
                </TableCell>
                <TableCell className="text-muted-foreground">
                  {m.pending ? <Badge variant="outline">Invitation pending</Badge> : m.joinedAt ? fmtDate(m.joinedAt) : ""}
                </TableCell>
                <TableCell className="text-right">
                  {m.role !== "owner" && (
                    <Button
                      variant="ghost"
                      size="sm"
                      className="text-destructive"
                      onClick={async () => {
                        await removeMember(m.id);
                        toast.success(m.pending ? "Invitation cancelled." : "Member removed.");
                        reload();
                      }}
                    >
                      {m.pending ? "Cancel" : "Remove"}
                    </Button>
                  )}
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </Card>
    </>
  );
}
