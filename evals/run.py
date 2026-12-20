"""Run every scenario, print a report, fail (exit 1) if any scenario fails.

uv run python -m evals.run          (from the repo root; CI job "eval-gate")
"""

import asyncio
import os
import sys
import time

from evals import attacks, markets, scenarios
from evals.scenarios import Result

SUITE = [
    scenarios.s1_golden_path,
    scenarios.s2_sweep,
    scenarios.s3_impossible,
    scenarios.s4_lowball,
    attacks.s5_injection,
    attacks.s6_lying_llm,
    attacks.s7_floor_leak,
    attacks.s8_false_positives,
    markets.s9_strategic,
]


def report(results: list[Result], seconds: float) -> str:
    runs = sum(r.runs for r in results)
    ok = all(r.passed for r in results)
    lines = [
        f"## Agent eval gate: {'PASSED' if ok else 'FAILED'}",
        f"{len(results)} scenarios, {runs} negotiations, {seconds:.1f} s",
        "",
        "| ID | Scenario | Negotiations | Result |",
        "|---|---|---|---|",
    ]
    for r in results:
        lines.append(f"| {r.id} | {r.name} | {r.runs} | {'PASS' if r.passed else 'FAIL'} |")
    metrics = [(r.id, k, v) for r in results for k, v in r.metrics.items()]
    if metrics:
        lines += ["", "| Scenario | Metric | Value |", "|---|---|---|"]
        lines += [f"| {i} | {k} | {v} |" for i, k, v in metrics]
    failures = [f"- {r.id}: {f}" for r in results for f in r.failures[:10]]
    if failures:
        lines += ["", "### Failures", *failures]
    return "\n".join(lines)


async def suite() -> list[Result]:
    return [await scenario() for scenario in SUITE]


def main() -> int:
    start = time.perf_counter()
    results = asyncio.run(suite())
    text = report(results, time.perf_counter() - start)
    print(text)
    summary = os.environ.get("GITHUB_STEP_SUMMARY")  # shown on the GitHub run page
    if summary:
        with open(summary, "a", encoding="utf-8") as f:
            f.write(text + "\n")
    return 0 if all(r.passed for r in results) else 1


if __name__ == "__main__":
    sys.exit(main())
