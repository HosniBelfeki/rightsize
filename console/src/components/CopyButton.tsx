import { useState } from "react";
import { Button } from "./ui/button";

export function CopyButton({ text, label = "Copy", variant = "outline" }: { text: string; label?: string; variant?: "outline" | "solid" }) {
  const [done, setDone] = useState(false);
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(text);
    } catch {
      const ta = document.createElement("textarea");
      ta.value = text;
      document.body.appendChild(ta);
      ta.select();
      document.execCommand("copy");
      ta.remove();
    }
    setDone(true);
    setTimeout(() => setDone(false), 1600);
  };
  return (
    <Button type="button" size="sm" variant={variant} onClick={copy} aria-live="polite">
      {done ? "✓ Copied" : label}
    </Button>
  );
}
