"""Run the queue: `uv run -m agent --cap 5`. One claim: `uv run -m agent CLM-1001`."""

import argparse

from agent.main import recover, work_claim
from agent.queue_agent import run_queue


def main(args: list[str]) -> None:
    """Work one named claim, or run the queue up to the cap."""
    parser = argparse.ArgumentParser(prog="uv run -m agent")
    parser.add_argument("claim_id", nargs="?", help="work only this claim")
    parser.add_argument("--cap", type=int, help="work at most this many claims")
    options = parser.parse_args(args)
    if options.claim_id:
        recover()
        print(work_claim(options.claim_id))
    else:
        print(run_queue(options.cap))


if __name__ == "__main__":
    import sys

    main(sys.argv[1:])
