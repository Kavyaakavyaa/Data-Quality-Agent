import { statusLabels } from '@/lib/labels';

interface StatusBadgeProps {
  status: string;
}

const statusStyles: Record<string, string> = {
  passed: 'badge-success',
  failed: 'badge-danger',
  warning: 'badge-warning',
  error: 'badge-danger',
  pending: 'badge-neutral',
  running: 'badge-info',
  completed: 'badge-success',
  cancelled: 'badge-neutral',
  low: 'badge-neutral',
  medium: 'badge-warning',
  high: 'badge-danger',
  critical: 'badge-danger',
};

export default function StatusBadge({ status }: StatusBadgeProps) {
  const style = statusStyles[status] || 'badge-neutral';
  const label = statusLabels[status] || status;
  return <span className={style}>{label}</span>;
}
