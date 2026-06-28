export interface AgentStep {
  id: number;
  agent_name: string;
  status: string;
  output: string | null;
  order: number;
  created_at: string;
  completed_at: string | null;
}

export function calcProgress(steps: AgentStep[]): number {
  if (steps.length === 0) return 0;
  const done = steps.filter((s) => s.status === 'COMPLETED' || s.status === 'FAILED').length;
  return Math.round((done / steps.length) * 100);
}
