# main.py
# CLI entry point for the AI Game Glitch Investigator.
#
# Usage:
#   Interactive mode : python main.py
#   Single report    : python main.py --report "My hints are backwards"
#   Quiet mode       : python main.py --report "..." --quiet

import argparse
import sys

from glitch_agent import GlitchAgent


BANNER = """
╔══════════════════════════════════════════════════╗
║       🎮  AI Game Glitch Investigator  🔍        ║
║  Describe a game bug and get an AI diagnosis.    ║
║  Type 'quit' or press Ctrl+C to exit.            ║
╚══════════════════════════════════════════════════╝
"""

DIVIDER = "━" * 52


def print_result(result: dict, quiet: bool = False) -> None:
    """
    Render the structured investigation summary after all 8 steps have run.
    The agent's step-by-step output is already on screen; this adds the
    formatted summary block below it.
    """
    status = result.get("status", "completed")

    print()
    print(DIVIDER)

    # Status-aware summary header
    if status == "needs_revision":
        print("  ⚠  Report Rejected")
    elif status == "insufficient_info":
        print("  ⚠  Insufficient Information — Cannot Diagnose")
    elif status == "low_confidence":
        print("  ⚠  Investigation Summary  (low confidence)")
    else:
        print("  ✓  Investigation Summary")

    print(DIVIDER)

    # ── Guardrail rejection ───────────────────────────────────────────
    if not result["guardrail_passed"]:
        print(f"  Reason : {result['error']}")
        print(DIVIDER)
        return

    # ── Other errors ──────────────────────────────────────────────────
    if result.get("error"):
        print(f"  Error  : {result['error']}")
        if result.get("diagnosis"):
            print(f"  {result['diagnosis']}")
        print(DIVIDER)
        return

    # ── Category + Confidence ─────────────────────────────────────────
    bar = _make_bar(result["confidence"])
    print(f"  Category   : {result['category']}")
    print(f"  Confidence : {bar} {result['confidence']:.0%}")

    # ── Vagueness prompts — show the actual questions, not just a count ──
    missing = result.get("missing_details", [])
    if missing and not quiet:
        print()
        print("  To improve this diagnosis, add:")
        print("  " + "─" * 48)
        for prompt in missing:
            print(f"  ·  {prompt}")

    # ── Retrieved Evidence ────────────────────────────────────────────
    matches = result.get("retrieved_matches", [])
    if matches and not quiet:
        print()
        print("  Retrieved Evidence  (RAG — what grounded this diagnosis)")
        print("  " + "─" * 48)
        for i, m in enumerate(matches, 1):
            score_bar = _make_bar(m["score"], width=8)
            title    = m.get("title", "Unknown")
            category = m.get("category", "?")
            score    = m["score"]
            cause_full  = m.get("cause", "")
            # First sentence only, truncated to 88 chars
            cause_short = (cause_full.split(".")[0] + ".") if cause_full else "—"
            if len(cause_short) > 88:
                cause_short = cause_short[:85] + "…"
            print(f"  [{i}] {score_bar} {score:.2f}  {title}  ({category})")
            print(f"       ↳ {cause_short}")

    # ── Likely Causes ─────────────────────────────────────────────────
    causes = result.get("causes", [])
    if causes:
        print()
        print("  Likely Causes")
        print("  " + "─" * 48)
        for c in causes:
            print(f"  • {c}")

    # ── Debugging / Fix Steps ─────────────────────────────────────────
    fix_steps = result.get("fix_steps", [])
    if fix_steps:
        print()
        print("  Debugging Steps")
        print("  " + "─" * 48)
        for i, step in enumerate(fix_steps, 1):
            print(f"  {i}. {step}")

    # ── Self-Check ────────────────────────────────────────────────────
    self_check = result.get("self_check", "")
    if self_check:
        print()
        print("  Self-Check")
        print("  " + "─" * 48)
        # Word-wrap at 70 chars for readability
        words = self_check.split()
        line, lines = [], []
        for word in words:
            if sum(len(w) + 1 for w in line) + len(word) > 70:
                lines.append(" ".join(line))
                line = [word]
            else:
                line.append(word)
        if line:
            lines.append(" ".join(line))
        for ln in lines:
            print(f"  {ln}")

    # ── Latency ───────────────────────────────────────────────────────
    if result.get("latency_ms"):
        print()
        print(f"  Total latency : {result['latency_ms']} ms")

    print(DIVIDER)


def _make_bar(value: float, width: int = 10) -> str:
    """Return a simple ASCII progress bar, e.g. '████████░░'."""
    filled = round(value * width)
    return "█" * filled + "░" * (width - filled)


def run_interactive(agent: GlitchAgent) -> None:
    print(BANNER)
    while True:
        try:
            report = input("Enter bug report:\n> ").strip()
        except (KeyboardInterrupt, EOFError):
            print("\nGoodbye.")
            break

        if report.lower() in {"quit", "exit", "q"}:
            print("Goodbye.")
            break

        if not report:
            continue

        print()
        result = agent.investigate(report)
        print_result(result)
        print()


def run_single(agent: GlitchAgent, report: str, quiet: bool) -> None:
    print()
    result = agent.investigate(report)
    print_result(result, quiet=quiet)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="AI Game Glitch Investigator — diagnose game bugs with Claude"
    )
    parser.add_argument(
        "--report",
        type=str,
        default=None,
        help="Bug report string (skips interactive mode)",
    )
    parser.add_argument(
        "--quiet",
        action="store_true",
        help="Print only the structured summary, not the full diagnosis text",
    )
    args = parser.parse_args()

    agent = GlitchAgent()

    if args.report:
        run_single(agent, args.report.strip(), quiet=args.quiet)
    else:
        run_interactive(agent)


if __name__ == "__main__":
    main()
