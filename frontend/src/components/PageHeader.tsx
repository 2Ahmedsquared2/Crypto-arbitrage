interface Props {
  title: string;
  description?: string;
}

export default function PageHeader({ title, description }: Props) {
  return (
    <div className="mb-8 text-center">
      <h2 className="text-2xl font-bold text-white tracking-tight">{title}</h2>
      {description && (
        <p className="text-sm text-neutral-500 mt-1.5 max-w-2xl mx-auto leading-relaxed">{description}</p>
      )}
    </div>
  );
}
