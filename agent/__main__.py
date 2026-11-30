"""Work every waiting claim: `uv run -m agent`, or one: `uv run -m agent CLM-1001`."""

import sys
import uuid

from agent.main import fetch, run


def work(claim_id: str) -> None:
    """Run the agent on one claim and print where the claim ends up."""
    run(claim_id, f"{claim_id}-{uuid.uuid4().hex[:8]}")
    claim = fetch(f"/api/claims/{claim_id}")
    print(
        f"{claim_id}: {claim['status']}, {claim['decision']}, payout {claim['payout']}"
    )
    print(f"  {claim['reason']}")


def main(claim_ids: list[str]) -> None:
    """Work the given claims, or every waiting claim in queue order."""
    if not claim_ids:
        queue = fetch("/api/claims")
        claim_ids = [c["claim_id"] for c in queue if c["status"] == "waiting"]
    for claim_id in claim_ids:
        work(claim_id)


if __name__ == "__main__":
    main(sys.argv[1:])
