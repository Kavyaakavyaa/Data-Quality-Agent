interface HelpBoxProps {
  title?: string;
  children: React.ReactNode;
  variant?: 'info' | 'warning' | 'success';
}

const styles = {
  info: 'bg-blue-50 border-blue-200 text-blue-900',
  warning: 'bg-amber-50 border-amber-200 text-amber-900',
  success: 'bg-green-50 border-green-200 text-green-900',
};

export default function HelpBox({ title, children, variant = 'info' }: HelpBoxProps) {
  return (
    <div className={`border rounded-lg p-4 text-sm ${styles[variant]}`}>
      {title && <p className="font-semibold mb-1">{title}</p>}
      <div className="leading-relaxed">{children}</div>
    </div>
  );
}
