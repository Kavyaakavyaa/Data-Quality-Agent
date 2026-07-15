/** Plain-English labels for non-technical users */

export const statusLabels: Record<string, string> = {
  passed: 'Passed',
  failed: 'Failed',
  warning: 'Needs review',
  error: 'Error',
  pending: 'Waiting to start',
  running: 'In progress',
  completed: 'Finished',
  cancelled: 'Cancelled',
  low: 'Low priority',
  medium: 'Medium',
  high: 'High priority',
  critical: 'Critical',
};

export const scoreBandLabels: Record<string, string> = {
  Excellent: 'Excellent — your data looks great',
  Good: 'Good — minor issues to watch',
  'Needs Attention': 'Needs attention — some problems found',
  Poor: 'Poor — several data problems',
  Critical: 'Critical — urgent fixes needed',
};

export const scanModes = [
  {
    value: 'basic',
    label: 'Quick check',
    description: 'Runs only the checks you have already set up. Fastest option.',
  },
  {
    value: 'standard',
    label: 'Recommended',
    description: 'Runs your checks plus automatically creates common checks (missing values, bad emails, etc.). Best for most users.',
  },
  {
    value: 'advanced',
    label: 'Deep analysis',
    description: 'Like Recommended, but also studies each column in detail before checking.',
  },
  {
    value: 'recursive',
    label: 'AI-assisted (needs Ollama)',
    description: 'Uses AI to suggest extra checks based on what it finds. Requires Ollama running locally.',
  },
];

export const severityOptions = [
  { value: '', label: 'All issues' },
  { value: 'low', label: 'Low priority and above' },
  { value: 'medium', label: 'Medium and above' },
  { value: 'high', label: 'High priority and above' },
  { value: 'critical', label: 'Critical only' },
];

export const dimensionLabels: Record<string, string> = {
  completeness: 'Missing data',
  validity: 'Invalid values',
  uniqueness: 'Duplicates',
  consistency: 'Inconsistent data',
  referential_integrity: 'Broken links between tables',
  timeliness: 'Outdated data',
};
