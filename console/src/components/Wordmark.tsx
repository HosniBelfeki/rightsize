export function Wordmark({ size = "md" }: { size?: "md" | "lg" }) {
  const big = size === "lg";
  return (
    <span className="inline-flex items-end gap-2 select-none">
      <span className={big ? "display text-6xl leading-none" : "display text-[1.7rem] leading-none"}>
        Right<span className="text-grade-a">Size</span>
      </span>
      <span
        className={
          big
            ? "label mb-1.5 border border-ink px-1.5 py-0.5 text-ink tracking-[0.2em]"
            : "label mb-0.5 border border-ink px-1 py-px text-[0.6rem] text-ink"
        }
      >
        Cloud
      </span>
    </span>
  );
}
