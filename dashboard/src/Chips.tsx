import type { Decision, Status, TodoStatus } from "./api";
import { decisionLabels, statusLabels, todoLabels } from "./format";

export function StatusChip({ status }: Readonly<{ status: Status }>) {
  return (
    <span className={`chip status-${status}`}>{statusLabels[status]}</span>
  );
}

export function DecisionChip({ decision }: Readonly<{ decision: Decision }>) {
  return (
    <span className={`chip decision-${decision}`}>
      {decisionLabels[decision]}
    </span>
  );
}

export function TodoChip({ status }: Readonly<{ status: TodoStatus }>) {
  return <span className={`chip todo-${status}`}>{todoLabels[status]}</span>;
}
