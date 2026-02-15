interface Props {
  label: string;
  value: string;
  sub?: string;
}

export default function MetricCard({ label, value, sub }: Props) {
  return (
    <div className="bg-surface-alt border border-border rounded-xl px-5 py-4 transition-colors hover:border-accent/20">
      <p className="text-[11px] text-neutral-500 uppercase tracking-wider font-medium">{label}</p>
      <p className="text-2xl font-bold text-accent mt-1 tabular-nums">{value}</p>
      {sub && <p className="text-xs text-neutral-400 mt-1">{sub}</p>}
    </div>
  );
}
