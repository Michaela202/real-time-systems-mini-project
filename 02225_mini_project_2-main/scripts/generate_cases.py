from __future__ import annotations

"""CLI wrapper for the course test-case generator."""

import argparse
import sys
from pathlib import Path


def main() -> None:
    """Generate test cases using the course generator tool."""
    parser = argparse.ArgumentParser(description="Generate TSN test cases using the course generator.")
    parser.add_argument("--config", required=True, help="Path to *_config.json.")
    parser.add_argument("--seed", type=int, default=None, help="Optional random seed.")
    args = parser.parse_args()

    repo_root = Path(__file__).resolve().parent.parent
    sys.path.insert(0, str(repo_root))
    generator_root = repo_root / "vendor" / "tsn-test-cases-main"
    if not generator_root.exists():
        raise FileNotFoundError(
            f"Generator not found at {generator_root}. Did you download tsn-test-cases into vendor/?"
        )

    sys.path.insert(0, str(generator_root))
    from tsn_case_gen_.app.tsn_case_gen import TSNTestCaseGenerator

    gen = TSNTestCaseGenerator(config_path=args.config, seed=args.seed, verbose=False)
    gen.generate_test_cases()


if __name__ == "__main__":
    main()
