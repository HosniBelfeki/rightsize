import * as D from "@radix-ui/react-dialog";
import type { ReactNode } from "react";

export const Dialog = D.Root;
export const DialogTrigger = D.Trigger;
export const DialogClose = D.Close;

export function DialogContent({ title, description, children }: { title: string; description?: string; children: ReactNode }) {
  return (
    <D.Portal>
      <D.Overlay className="fixed inset-0 z-40 bg-ink/40 backdrop-blur-[2px]" />
      <D.Content className="fixed left-1/2 top-1/2 z-50 w-[min(560px,calc(100vw-2rem))] -translate-x-1/2 -translate-y-1/2 border border-ink bg-paper focus:outline-none">
        <div className="ramp h-1" />
        <div className="p-7">
          <D.Title className="display text-4xl mb-1">{title}</D.Title>
          {description ? (
            <D.Description className="text-sm text-muted mb-6">{description}</D.Description>
          ) : (
            <D.Description className="sr-only">{title}</D.Description>
          )}
          {children}
        </div>
        <D.Close className="absolute right-4 top-4 h-8 w-8 text-muted hover:text-ink cursor-pointer" aria-label="Close">
          ✕
        </D.Close>
      </D.Content>
    </D.Portal>
  );
}
