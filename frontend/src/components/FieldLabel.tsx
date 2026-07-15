interface FieldLabelProps {
  label: string;
  hint?: string;
  htmlFor?: string;
}

export default function FieldLabel({ label, hint, htmlFor }: FieldLabelProps) {
  return (
    <div className="mb-1">
      <label htmlFor={htmlFor} className="block text-sm font-medium text-slate-800">
        {label}
      </label>
      {hint && <p className="text-xs text-slate-500 mt-0.5">{hint}</p>}
    </div>
  );
}
