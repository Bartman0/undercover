"""Restore the claims queue to its starting state: uv run -m backend.seed."""

from backend.store import db_path, seed

if __name__ == "__main__":
    seed()
    print(f"Seeded {db_path()}")
