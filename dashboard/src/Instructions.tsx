import { useJson } from "./useJson";

export function Instructions() {
  const { data } = useJson<{ text: string }>("/api/instructions");
  return (
    <section className="panel">
      <h1>Instructies van de agent</h1>
      <p className="muted">
        Alleen lezen. Dit zijn de instructies waarmee de UnderCover Agent elke
        claim behandelt.
      </p>
      {data ? <pre className="instructions">{data.text}</pre> : <p>Laden…</p>}
    </section>
  );
}
