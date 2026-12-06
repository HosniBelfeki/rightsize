import type { Metadata } from "next";
import { FaqList } from "@/components/marketing/faq-list";

export const metadata: Metadata = { title: "FAQ" };

export default function FaqPage() {
  return (
    <div className="mx-auto max-w-3xl px-4 py-16">
      <h1 className="text-4xl font-semibold tracking-tight">Frequently asked questions</h1>
      <div className="mt-8">
        <FaqList />
      </div>
    </div>
  );
}
