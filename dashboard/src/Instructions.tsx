import { useJson } from "./useJson";

export interface AgentInstructions {
  queue: string;
  claim: string;
}

export function Instructions() {
  const { data } = useJson<AgentInstructions>("/api/instructions");
  return (
    <>
      <section className="panel">
        <h1>Instructies van de agent</h1>
        <p className="muted">
          Alleen lezen. De UnderCover Agent werkt de wachtrij af met de eerste
          instructies, en geeft elke claim aan een helper die de tweede volgt.
        </p>
      </section>
      <section className="panel">
        <h2>De wachtrij afwerken</h2>
        {data ? (
          <pre className="instructions">{data.queue}</pre>
        ) : (
          <p>Laden…</p>
        )}
      </section>
      <section className="panel">
        <h2>Een claim behandelen</h2>
        {data ? (
          <pre className="instructions">{data.claim}</pre>
        ) : (
          <p>Laden…</p>
        )}
      </section>
    </>
  );
}
