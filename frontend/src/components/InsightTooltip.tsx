import type { TooltipProps } from "recharts";

interface Props extends TooltipProps<number, string> {
  insight: string;
  valueFormatter?: (value: number) => string;
}

/**
 * Dark-themed Recharts tooltip that appends a short explanatory sentence.
 */
export default function InsightTooltip({
  active,
  payload,
  label,
  insight,
  valueFormatter,
}: Props) {
  if (!active || !payload?.length) return null;

  return (
    <div className="bg-[#111] border border-[#2a2a2a] rounded-lg px-3 py-2.5 text-xs max-w-[240px] shadow-lg">
      {label !== undefined && label !== null && (
        <p className="text-neutral-400 mb-1.5 font-medium">{label}</p>
      )}
      {payload.map((entry, i) => (
        <p key={i} className="mb-0.5 flex justify-between gap-3">
          <span className="text-neutral-400">{entry.name}</span>
          <span style={{ color: entry.color ?? "#ddd" }} className="font-medium">
            {valueFormatter
              ? valueFormatter(entry.value as number)
              : typeof entry.value === "number"
                ? entry.value.toLocaleString(undefined, { maximumFractionDigits: 2 })
                : entry.value}
          </span>
        </p>
      ))}
      <p className="text-neutral-500 mt-2 italic text-[10px] leading-snug border-t border-[#2a2a2a] pt-1.5">
        {insight}
      </p>
    </div>
  );
}
