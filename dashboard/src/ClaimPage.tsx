import { useState, type SubmitEvent } from "react";
import {
  postJson,
  type Claim,
  type ClaimHistory,
  type Handler,
  type Policy,
  type Step,
} from "./api";
import { DecisionChip, StatusChip } from "./Chips";
import { claimType, date, money, stepLabels, time } from "./format";
import { useJson } from "./useJson";

const REFRESH_MS = 2000;

export function ClaimPage({ claimId }: Readonly<{ claimId: string }>) {
  const claim = useJson<Claim>(`/api/claims/${claimId}`, REFRESH_MS);
  const steps = useJson<Step[]>(`/api/claims/${claimId}/steps`, REFRESH_MS);
  if (!claim.data) return <p>Laden…</p>;
  const c = claim.data;

  return (
    <>
      <div className="title">
        <h1>
          <span className="mono">{c.claim_id}</span> {c.summary}
        </h1>
        <StatusChip status={c.status} />
      </div>
      <div className="columns">
        <div>
          <ClaimPanel claim={c} />
          <PolicyPanel policyId={c.policy_id} />
          <HistoryPanel customerId={c.customer_id} />
        </div>
        <div>
          <DecisionPanel claim={c} onSignedOff={claim.setData} />
          <ReadPanel steps={steps.data ?? []} />
          <StepsPanel steps={steps.data ?? []} />
        </div>
      </div>
    </>
  );
}

function ClaimPanel({ claim }: Readonly<{ claim: Claim }>) {
  return (
    <section className="panel">
      <h2>Claim</h2>
      <dl>
        <dt>Soort</dt>
        <dd>{claimType(claim.claim_type)}</dd>
        <dt>Datum incident</dt>
        <dd className="mono">{date(claim.incident_date)}</dd>
        <dt>Plaats</dt>
        <dd>{claim.incident_location}</dd>
        <dt>Ingediend</dt>
        <dd className="mono">{date(claim.submitted_on)}</dd>
      </dl>
      <h3>Verhaal van de klant</h3>
      <p>{claim.story}</p>
      <h3>Kosten</h3>
      <table>
        <tbody>
          {claim.items.map((item) => (
            <tr key={item.description}>
              <td>{item.description}</td>
              <td className="muted">{item.category}</td>
              <td className="mono num">{money(item.amount)}</td>
            </tr>
          ))}
          <tr className="total">
            <td>Totaal geclaimd</td>
            <td />
            <td className="mono num">{money(claim.amount_claimed)}</td>
          </tr>
        </tbody>
      </table>
      <h3>Documenten</h3>
      {claim.documents.map((doc) => (
        <details key={doc.name}>
          <summary>{doc.name}</summary>
          <p>{doc.content}</p>
        </details>
      ))}
    </section>
  );
}

function PolicyPanel({ policyId }: Readonly<{ policyId: string }>) {
  const { data: policy } = useJson<Policy>(`/api/policies/${policyId}`);
  return (
    <section className="panel">
      <h2>Polis</h2>
      {policy ? (
        <dl>
          <dt>Polis</dt>
          <dd className="mono">{policy.policy_id}</dd>
          <dt>Pakket</dt>
          <dd>{policy.plan_details.name}</dd>
          <dt>Aanvullingen</dt>
          <dd>
            {policy.add_on_details.map((a) => a.name).join(", ") || "Geen"}
          </dd>
          <dt>Gekocht op</dt>
          <dd className="mono">{date(policy.purchased_on)}</dd>
          <dt>Reis</dt>
          <dd>
            {policy.trip.destination},{" "}
            <span className="mono">
              {date(policy.trip.departs_on)} tot {date(policy.trip.returns_on)}
            </span>
          </dd>
          <dt>Reissom</dt>
          <dd className="mono">{money(policy.trip.trip_cost)}</dd>
          <dt>Reizigers</dt>
          <dd>{policy.travelers.join(", ")}</dd>
        </dl>
      ) : (
        <p>Laden…</p>
      )}
    </section>
  );
}

function HistoryPanel({ customerId }: Readonly<{ customerId: string }>) {
  const { data: history } = useJson<ClaimHistory>(
    `/api/customers/${customerId}/claim-history`,
  );
  if (!history) return null;
  return (
    <section className="panel">
      <h2>Klant en eerdere claims</h2>
      <p>
        {history.name}, klant sinds{" "}
        <span className="mono">{date(history.customer_since)}</span>
      </p>
      {history.previous_claims.length === 0 ? (
        <p className="muted">Geen eerdere claims.</p>
      ) : (
        <ul>
          {history.previous_claims.map((p) => (
            <li key={p.claim_id}>
              <span className="mono">{date(p.filed_on)}</span> {p.summary} (
              {p.outcome}, <span className="mono">{money(p.amount_paid)}</span>)
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

function DecisionPanel({
  claim,
  onSignedOff,
}: Readonly<{
  claim: Claim;
  onSignedOff: (claim: Claim) => void;
}>) {
  const { data: handlers } = useJson<Handler[]>("/api/handlers");
  const signedOffBy = handlers?.find(
    (h) => h.handler_id === claim.signed_off_by,
  )?.name;

  return (
    <section className="panel">
      <h2>Besluit</h2>
      {claim.decision ? (
        <>
          <p className="decision">
            <DecisionChip decision={claim.decision} />
            {claim.decision === "approve" && (
              <span className="mono amount">{money(claim.payout ?? 0)}</span>
            )}
          </p>
          <p>{claim.reason}</p>
          <p className="muted">Polisvoorwaarden: {claim.policy_section}</p>
          {claim.paid_amount !== null && (
            <p>
              Uitbetaald:{" "}
              <span className="mono">{money(claim.paid_amount)}</span>
              {signedOffBy && `, met akkoord van ${signedOffBy}`}
            </p>
          )}
        </>
      ) : (
        <p className="muted">
          {claim.status === "for_handler"
            ? "De agent kon deze claim twee keer niet afhandelen. Een behandelaar neemt hem over."
            : "Nog geen besluit."}
        </p>
      )}
      {claim.status === "awaiting_signoff" && handlers && (
        <SignOff
          claimId={claim.claim_id}
          handlers={handlers}
          onDone={onSignedOff}
        />
      )}
    </section>
  );
}

function SignOff({
  claimId,
  handlers,
  onDone,
}: Readonly<{
  claimId: string;
  handlers: Handler[];
  onDone: (claim: Claim) => void;
}>) {
  const [handlerId, setHandlerId] = useState(handlers.at(0)?.handler_id ?? "");
  const submit = (event: SubmitEvent<HTMLFormElement>) => {
    event.preventDefault();
    void postJson<Claim>(`/api/claims/${claimId}/sign-off`, {
      handler_id: handlerId,
    }).then(onDone);
  };

  return (
    <form className="signoff" onSubmit={submit}>
      <p>Deze uitbetaling wacht op akkoord van een behandelaar.</p>
      <label>
        Behandelaar{" "}
        <select
          value={handlerId}
          onChange={(event) => {
            setHandlerId(event.target.value);
          }}
        >
          {handlers.map((h) => (
            <option key={h.handler_id} value={h.handler_id}>
              {h.name}
            </option>
          ))}
        </select>
      </label>
      <button type="submit">Akkoord geven en uitbetalen</button>
    </form>
  );
}

function firstLine(text: string): string {
  return text.split("\n")[0] ?? text;
}

function ReadPanel({ steps }: Readonly<{ steps: Step[] }>) {
  const read = [
    ...new Set(
      steps.filter((s) => s.kind === "read").map((s) => firstLine(s.text)),
    ),
  ];
  return (
    <section className="panel">
      <h2>Gelezen in voorwaarden en handboek</h2>
      {read.length === 0 ? (
        <p className="muted">De agent heeft nog niets opgezocht.</p>
      ) : (
        <ul className="reads" aria-label="Gelezen secties">
          {read.map((title) => (
            <li key={title}>{title}</li>
          ))}
        </ul>
      )}
    </section>
  );
}

function StepText({ step }: Readonly<{ step: Step }>) {
  if (step.kind === "tool_result" || step.kind === "read") {
    const title =
      step.kind === "read" ? firstLine(step.text) : step.text.split(":")[0];
    return (
      <details>
        <summary className="mono">{title}</summary>
        <pre>{step.text}</pre>
      </details>
    );
  }
  return (
    <p className={step.kind === "tool_call" ? "mono" : undefined}>
      {step.text}
    </p>
  );
}

function StepsPanel({ steps }: Readonly<{ steps: Step[] }>) {
  return (
    <section className="panel">
      <h2>Stappen van de agent</h2>
      {steps.length === 0 ? (
        <p className="muted">De agent heeft nog niets gedaan.</p>
      ) : (
        <ol className="steps">
          {steps.map((step) => (
            <li key={step.step_id} className={`step ${step.kind}`}>
              <span className="step-kind">{stepLabels[step.kind]}</span>{" "}
              <time className="mono">{time(step.created_at)}</time>
              <StepText step={step} />
            </li>
          ))}
        </ol>
      )}
    </section>
  );
}
