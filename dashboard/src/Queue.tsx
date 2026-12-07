import type { ClaimSummary } from "./api";
import { DecisionChip, StatusChip } from "./Chips";
import { claimType, date, money, STATUSES } from "./format";
import { Todos } from "./Todos";
import { useJson } from "./useJson";

export function Queue() {
  const { data: claims } = useJson<ClaimSummary[]>("/api/claims", 3000);
  if (!claims) return <p>Laden…</p>;

  return (
    <>
      <Todos />
      <section className="panel">
        <h1>Wachtrij</h1>
        <ul className="counts" aria-label="Claims per status">
          {STATUSES.map((status) => (
            <li key={status}>
              <StatusChip status={status} />
              <span className="mono">
                {claims.filter((c) => c.status === status).length}
              </span>
            </li>
          ))}
        </ul>
        <table>
          <thead>
            <tr>
              <th>Claim</th>
              <th>Klant</th>
              <th>Soort</th>
              <th>Omschrijving</th>
              <th>Ingediend</th>
              <th className="num">Geclaimd</th>
              <th>Status</th>
              <th>Besluit</th>
            </tr>
          </thead>
          <tbody>
            {claims.map((claim) => (
              <tr key={claim.claim_id}>
                <td>
                  <a className="mono" href={`#/claims/${claim.claim_id}`}>
                    {claim.claim_id}
                  </a>
                </td>
                <td>{claim.customer_name}</td>
                <td>{claimType(claim.claim_type)}</td>
                <td>{claim.summary}</td>
                <td className="mono">{date(claim.submitted_on)}</td>
                <td className="mono num">{money(claim.amount_claimed)}</td>
                <td>
                  <StatusChip status={claim.status} />
                </td>
                <td>
                  {claim.decision && <DecisionChip decision={claim.decision} />}
                  {claim.payout !== null && claim.decision === "approve" && (
                    <span className="mono"> {money(claim.payout)}</span>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>
    </>
  );
}
