# evaluator.py
# Evaluation suite for AI Game Glitch Investigator.
#
# Runs 12 predefined test cases covering:
#   - valid bug reports across all major categories (TC-01 to TC-08)
#   - vagueness detection — valid report but flagged for missing detail (TC-09)
#   - guardrail rejection: too short, gibberish, off-topic (TC-10 to TC-12)
#
# No API key required. The agent runs fully locally.
#
# Usage:
#   python evaluator.py
#
# Output:
#   - per-case result with check breakdown
#   - summary: total, passed, failed, accuracy, avg confidence
#   - failure mode analysis grouped by check type
#   - full JSON saved to logs/eval_results.json

import contextlib
import io
import json
import os
from collections import defaultdict
from datetime import datetime

from glitch_agent import GlitchAgent


# ─────────────────────────────────────────────────────────────────────────────
# Test cases
#
# 'behavior' keys — all optional except guardrail_pass:
#
#   guardrail_pass          bool   must the report pass validation?
#   category                str    expected bug category label
#   confidence_min          float  lowest acceptable confidence score
#   confidence_max          float  highest acceptable confidence (inflation check)
#   should_flag_vagueness   bool   True = missing_details should be non-empty
#   should_retrieve_evidence bool  True = retrieved_matches should be non-empty
#   status                  str    exact expected result["status"] value
# ─────────────────────────────────────────────────────────────────────────────

TEST_CASES = [
    # ── Valid reports: classification + retrieval ─────────────────────────────
    {
        "id": "TC-01",
        "description": "State management — secret number resets on click",
        "report": (
            "Every time I click the submit button the secret number changes "
            "to something new and I can never win the game."
        ),
        "behavior": {
            "guardrail_pass":           True,
            "category":                 "state_management",
            "confidence_min":           0.20,
            "should_flag_vagueness":    True,   # no platform, version, error msg
            "should_retrieve_evidence": True,
        },
    },
    {
        "id": "TC-02",
        "description": "Logic inversion — hints point the wrong direction",
        "report": (
            "The hints are backwards. When my guess is too high it says go higher, "
            "and when I am too low it tells me to go lower. The directions are wrong."
        ),
        "behavior": {
            "guardrail_pass":           True,
            "category":                 "logic_inversion",
            "confidence_min":           0.25,
            "should_retrieve_evidence": True,
        },
    },
    {
        "id": "TC-03",
        "description": "Type mismatch — two-digit comparison gives wrong result",
        "report": (
            "The comparison breaks for two-digit numbers. The game says 10 is "
            "less than 9, which is wrong. Single-digit numbers compare correctly."
        ),
        "behavior": {
            "guardrail_pass":           True,
            "category":                 "type_mismatch",
            "confidence_min":           0.20,
            "should_retrieve_evidence": True,
        },
    },
    {
        "id": "TC-04",
        "description": "History not cleared — old guesses persist on new game",
        "report": (
            "After winning and starting a new game, all my old guesses from "
            "the previous game are still showing in the history list."
        ),
        "behavior": {
            "guardrail_pass":           True,
            "category":                 "history_not_cleared",
            "confidence_min":           0.20,
            "should_retrieve_evidence": True,
        },
    },
    {
        "id": "TC-05",
        "description": "Score calculation — score drops to negative",
        "report": (
            "My score drops to negative numbers after just one wrong guess "
            "in hard mode. The penalty seems way too large."
        ),
        "behavior": {
            "guardrail_pass":           True,
            "category":                 "score_calculation",
            "confidence_min":           0.20,
            "should_retrieve_evidence": True,
        },
    },
    {
        "id": "TC-06",
        "description": "Physics bug — player falls through the floor",
        "report": (
            "My character falls through the floor when jumping near the edge "
            "of a platform. Collision detection seems broken at the boundary."
        ),
        "behavior": {
            "guardrail_pass":           True,
            "category":                 "physics_bug",
            "confidence_min":           0.20,
            "should_retrieve_evidence": True,
        },
    },
    {
        "id": "TC-07",
        "description": "Performance issue — FPS drops and game stutters",
        "report": (
            "The frame rate drops significantly after a few minutes of play. "
            "The game becomes very slow and laggy over time."
        ),
        "behavior": {
            "guardrail_pass":           True,
            "category":                 "performance_issue",
            "confidence_min":           0.20,
            "should_retrieve_evidence": True,
        },
    },
    {
        "id": "TC-08",
        "description": "Audio bug — sound effect loops indefinitely",
        "report": (
            "A sound effect keeps looping and never stops after it is triggered. "
            "The audio just plays on repeat forever until I restart the game."
        ),
        "behavior": {
            "guardrail_pass":           True,
            "category":                 "audio_bug",
            "confidence_min":           0.15,
            "should_retrieve_evidence": True,
        },
    },
    # ── Vagueness detection ───────────────────────────────────────────────────
    {
        "id": "TC-09",
        "description": "Vague valid report — should flag gaps, cap confidence",
        "report": "The game score is wrong and something seems broken.",
        "behavior": {
            "guardrail_pass":           True,
            "confidence_max":           0.55,   # must NOT claim high confidence
            "should_flag_vagueness":    True,   # must ask for more details
            "should_retrieve_evidence": True,
        },
    },
    # ── Guardrail blocks ──────────────────────────────────────────────────────
    {
        "id": "TC-10",
        "description": "GUARDRAIL — report too short to process",
        "report": "broken",
        "behavior": {
            "guardrail_pass": False,
            "status":         "needs_revision",
        },
    },
    {
        "id": "TC-11",
        "description": "GUARDRAIL — gibberish, no real game keywords",
        "report": "asdfghjkl qwerty zxcvbnm poiuyt",
        "behavior": {
            "guardrail_pass": False,
            "status":         "needs_revision",
        },
    },
    {
        "id": "TC-12",
        "description": "GUARDRAIL — completely off-topic report",
        "report": (
            "I want to know the weather forecast for tomorrow "
            "in New York City please."
        ),
        "behavior": {
            "guardrail_pass": False,
            "status":         "needs_revision",
        },
    },
]


# ─────────────────────────────────────────────────────────────────────────────
# Human-readable failure mode labels
# ─────────────────────────────────────────────────────────────────────────────

FAILURE_MODE_LABELS = {
    "guardrail":          "Guardrail mismatch (blocked valid or passed invalid input)",
    "category":           "Wrong category classified by keyword rules",
    "conf_min":           "Confidence below minimum threshold",
    "conf_max":           "Confidence above maximum (inflation on weak/vague report)",
    "vagueness_flagged":  "Missing-detail detection wrong (expected gaps not flagged)",
    "evidence_retrieved": "RAG retrieval returned no evidence when expected",
    "status":             "Wrong result status in output dict",
}


# ─────────────────────────────────────────────────────────────────────────────
# Check runner
# ─────────────────────────────────────────────────────────────────────────────

def _run_checks(result: dict, behavior: dict) -> dict[str, bool]:
    """
    Evaluate all applicable assertions for one test case.
    Only checks whose key exists in 'behavior' are evaluated.
    Returns {check_name: passed_bool}.
    """
    checks: dict[str, bool] = {}

    # Always checked
    checks["guardrail"] = (result["guardrail_passed"] == behavior["guardrail_pass"])

    if behavior.get("category") is not None:
        checks["category"] = (result["category"] == behavior["category"])

    if behavior.get("confidence_min") is not None:
        checks["conf_min"] = (result["confidence"] >= behavior["confidence_min"])

    if behavior.get("confidence_max") is not None:
        checks["conf_max"] = (result["confidence"] <= behavior["confidence_max"])

    if behavior.get("should_flag_vagueness") is not None:
        has_gaps = len(result.get("missing_details", [])) > 0
        checks["vagueness_flagged"] = (has_gaps == behavior["should_flag_vagueness"])

    if behavior.get("should_retrieve_evidence") is not None:
        has_evidence = len(result.get("retrieved_matches", [])) > 0
        checks["evidence_retrieved"] = (has_evidence == behavior["should_retrieve_evidence"])

    if behavior.get("status") is not None:
        checks["status"] = (result.get("status") == behavior["status"])

    return checks


# ─────────────────────────────────────────────────────────────────────────────
# Agent runner — suppresses the 8-step stdout output during eval for clean
# output. Captured output is stored so it can be shown for failing cases.
# Logger output (app.log + investigations.jsonl) is unaffected.
# ─────────────────────────────────────────────────────────────────────────────

def _run_silently(agent: GlitchAgent, report: str) -> tuple[dict, str]:
    """Run the agent with stdout captured. Returns (result, captured_text)."""
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        result = agent.investigate(report)
    return result, buf.getvalue()


def _evaluate_case(agent: GlitchAgent, tc: dict) -> dict:
    result, agent_output = _run_silently(agent, tc["report"])
    checks = _run_checks(result, tc["behavior"])
    passed = all(checks.values())

    return {
        "id":               tc["id"],
        "description":      tc["description"],
        "report":           tc["report"],
        "passed":           passed,
        "checks":           checks,
        "agent_output":     agent_output,       # printed only when case fails
        "result_status":    result.get("status", "unknown"),
        "category_got":     result["category"],
        "category_exp":     tc["behavior"].get("category"),
        "confidence":       result["confidence"],
        "missing_count":    len(result.get("missing_details", [])),
        "retrieved_count":  len(result.get("retrieved_matches", [])),
        "error":            result.get("error"),
    }


# ─────────────────────────────────────────────────────────────────────────────
# Output formatting
# ─────────────────────────────────────────────────────────────────────────────

WIDTH = 64

def _bar(value: float, width: int = 10) -> str:
    filled = round(value * width)
    return "█" * filled + "░" * (width - filled)


def _print_case(ev: dict, index: int, total: int) -> None:
    icon = "✓" if ev["passed"] else "✗"
    snip = ev["report"][:58] + ("…" if len(ev["report"]) > 58 else "")

    print(f"\n  {ev['id']}  [{index}/{total}]  {ev['description']}")
    print(f"  Report  : \"{snip}\"")

    # One-line check summary
    parts = [f"{k}:{'✓' if v else '✗'}" for k, v in ev["checks"].items()]
    print(f"  Checks  : {' | '.join(parts)}")

    if ev["passed"]:
        bar = _bar(ev["confidence"])
        cat = ev["category_got"] or "—"
        print(
            f"  Result  : PASS {icon}  "
            f"category={cat}  "
            f"confidence={bar} {ev['confidence']:.0%}"
        )
    else:
        print(f"  Result  : FAIL {icon}")
        for check_name, ok in ev["checks"].items():
            if not ok:
                label = FAILURE_MODE_LABELS.get(check_name, check_name)
                detail = ""
                if check_name == "category":
                    detail = f"  (expected={ev['category_exp']!r}, got={ev['category_got']!r})"
                elif check_name in ("conf_min", "conf_max"):
                    detail = f"  (got={ev['confidence']:.0%})"
                elif check_name == "guardrail":
                    detail = f"  (status={ev['result_status']!r})"
                print(f"         ✗ {label}{detail}")

        # Print the captured agent output to make the failure debuggable
        captured = ev["agent_output"].strip()
        if captured:
            print("  ── agent output ─────────────────────────")
            for line in captured.splitlines():
                print(f"    {line}")
            print("  ─────────────────────────────────────────")


def _print_summary(results: list[dict]) -> None:
    passed = [r for r in results if r["passed"]]
    failed = [r for r in results if not r["passed"]]
    total  = len(results)
    accuracy = len(passed) / total if total else 0.0

    # Average confidence over diagnosable cases only (exclude hard rejections)
    diagnosable = [r for r in results if r["result_status"] != "needs_revision"]
    avg_conf = (
        sum(r["confidence"] for r in diagnosable) / len(diagnosable)
        if diagnosable else 0.0
    )

    # Count failure modes across all failed checks
    failure_modes: dict[str, int] = defaultdict(int)
    for r in failed:
        for check_name, ok in r["checks"].items():
            if not ok:
                failure_modes[check_name] += 1

    print()
    print("=" * WIDTH)
    print("  Results")
    print("=" * WIDTH)
    print(f"  Total tests      : {total}")
    print(f"  Passed           : {len(passed)}")
    print(f"  Failed           : {len(failed)}")
    print(f"  Accuracy         : {accuracy:.1%}")
    print(f"  Avg confidence   : {avg_conf:.0%}  (diagnosable cases, n={len(diagnosable)})")

    if failed:
        print()
        print("  Failed cases:")
        for r in failed:
            failed_checks = [k for k, ok in r["checks"].items() if not ok]
            print(f"    {r['id']}  {r['description']}")
            print(f"         failing checks: {', '.join(failed_checks)}")

    if failure_modes:
        print()
        print("  Common failure modes:")
        for check_name, count in sorted(failure_modes.items(), key=lambda x: -x[1]):
            label = FAILURE_MODE_LABELS.get(check_name, check_name)
            noun  = "case" if count == 1 else "cases"
            print(f"    · {label}")
            print(f"      → {count} {noun}")

    if not failed:
        print()
        print("  All tests passed ✓")

    print("=" * WIDTH)


# ─────────────────────────────────────────────────────────────────────────────
# Entry point
# ─────────────────────────────────────────────────────────────────────────────

def run_evaluation() -> None:
    print("=" * WIDTH)
    print("  AI Game Glitch Investigator — Evaluation Suite")
    print(f"  {datetime.now().strftime('%Y-%m-%d %H:%M')}  |  {len(TEST_CASES)} test cases")
    print("=" * WIDTH)
    print("  Agent step output is suppressed during eval.")
    print("  It will be shown inline for any failing case.")

    agent = GlitchAgent()
    results: list[dict] = []

    for i, tc in enumerate(TEST_CASES, 1):
        ev = _evaluate_case(agent, tc)
        results.append(ev)
        _print_case(ev, i, len(TEST_CASES))

    _print_summary(results)

    # Persist results — strip agent_output (large, not useful in JSON)
    os.makedirs("logs", exist_ok=True)
    output_path = "logs/eval_results.json"
    saveable = [
        {k: v for k, v in r.items() if k != "agent_output"}
        for r in results
    ]
    payload = {
        "run_at":   datetime.now().isoformat(),
        "passed":   sum(1 for r in results if r["passed"]),
        "failed":   sum(1 for r in results if not r["passed"]),
        "total":    len(results),
        "accuracy": round(accuracy := sum(1 for r in results if r["passed"]) / len(results), 3),
        "avg_confidence": round(
            sum(r["confidence"] for r in results if r["result_status"] != "needs_revision")
            / max(1, sum(1 for r in results if r["result_status"] != "needs_revision")),
            3,
        ),
        "cases": saveable,
    }
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2)
    print(f"\n  Full results → {output_path}")


if __name__ == "__main__":
    run_evaluation()
