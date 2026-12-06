import type { Metadata } from "next";
import { AdminView } from "@/components/dashboard/admin-view";

export const metadata: Metadata = { title: "Admin" };

export default function Page() {
  return <AdminView />;
}
