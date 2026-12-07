import type { Run } from "./api";
import { TodoChip } from "./Chips";
import { date, time } from "./format";
import { useJson } from "./useJson";

function when(iso: string): string {
  return `${date(iso)} ${time(iso)}`;
}

export function Todos() {
  const { data: run } = useJson<Run | null>("/api/runs/current", 3000);
  if (run === undefined) return null;

  return (
    <section className="panel">
      <h2>Takenlijst van de agent</h2>
      {run === null ? (
        <p className="muted">De agent heeft de wachtrij nog niet gedraaid.</p>
      ) : (
        <>
          <p className="muted">
            Gestart <span className="mono">{when(run.started_at)}</span>, voor
            hoogstens <span className="mono">{run.cap}</span> claims.{" "}
            {run.finished_at ? (
              <>
                Klaar om <span className="mono">{time(run.finished_at)}</span>.
              </>
            ) : (
              "Bezig."
            )}
          </p>
          {run.todos.length === 0 ? (
            <p className="muted">De agent maakt zijn plan.</p>
          ) : (
            <ol className="todos" aria-label="Takenlijst">
              {run.todos.map((todo) => (
                <li key={todo.content}>
                  <TodoChip status={todo.status} />
                  <span>{todo.content}</span>
                </li>
              ))}
            </ol>
          )}
          {run.summary && (
            <>
              <h3>Samenvatting</h3>
              <p className="summary">{run.summary}</p>
            </>
          )}
        </>
      )}
    </section>
  );
}
