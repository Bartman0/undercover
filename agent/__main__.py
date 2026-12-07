"""Work every waiting claim: `uv run -m agent`, or one: `uv run -m agent CLM-1001`."""

import sys

from agent.main import fetch, work_claim


def main(claim_ids: list[str]) -> None:
    """Work the given claims, or every waiting claim in queue order."""
    if not claim_ids:
        queue = fetch("/api/claims")
        claim_ids = [c["claim_id"] for c in queue if c["status"] == "waiting"]
    for claim_id in claim_ids:
        print(work_claim(claim_id))


if __name__ == "__main__":
    main(sys.argv[1:])
