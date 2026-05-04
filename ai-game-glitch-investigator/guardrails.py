# guardrails.py
# Two public functions:
#
#   validate_report(report)  → (bool, str)
#       Hard gate — rejects reports that are empty, too short, too long,
#       gibberish, or completely off-topic. Called first; if it returns False
#       the agent stops immediately and logs the rejection.
#
#   assess_vagueness(report) → list[str]
#       Soft assessment — called only on reports that pass validate_report().
#       Returns a list of specific, actionable prompts for information that is
#       missing and would improve diagnosis quality. The agent continues even
#       when gaps are found, but confidence is penalised.

# ── Hard-gate constants ───────────────────────────────────────────────────────

GAME_KEYWORDS = {
    "game", "bug", "error", "glitch", "number", "guess", "hint",
    "score", "attempt", "crash", "wrong", "broken", "reset", "weird",
    "unexpected", "click", "button", "loop", "variable", "state",
    "session", "counter", "level", "win", "lose", "secret", "random",
    "history", "difficulty", "range", "higher", "lower", "comparison",
    "type", "integer", "string", "points", "status", "playing", "lost",
    "render", "texture", "sprite", "physics", "collision", "save", "load",
    "fps", "lag", "audio", "sound", "network", "multiplayer", "server",
}

MIN_CHARS = 15
MAX_CHARS = 800
MIN_WORDS = 4
MAX_AVG_WORD_LEN = 14


def validate_report(report: str) -> tuple[bool, str]:
    """
    Hard gate. Returns (True, "ok") to allow the report through, or
    (False, human-readable reason) to reject it before any processing.
    Checks run in order — first failure wins.
    """
    if not report or not report.strip():
        return False, "Report is empty. Please describe the bug you observed."

    stripped = report.strip()

    if len(stripped) < MIN_CHARS:
        return False, (
            f"Report is too short ({len(stripped)} chars). "
            "Describe what you observed in at least a sentence."
        )

    if len(stripped) > MAX_CHARS:
        return False, (
            f"Report is too long ({len(stripped)} chars). "
            f"Please summarize it in under {MAX_CHARS} characters."
        )

    words = stripped.split()

    if len(words) < MIN_WORDS:
        return False, (
            "Report is too vague. "
            "Use at least four words to describe what you observed."
        )

    avg_word_len = sum(len(w) for w in words) / len(words)
    if avg_word_len > MAX_AVG_WORD_LEN:
        return False, "Report appears to contain gibberish or non-English text."

    report_words = {w.lower().strip(".,!?\"'") for w in words}
    if not report_words.intersection(GAME_KEYWORDS):
        return False, (
            "This does not appear to describe a game bug. "
            "Please describe a specific issue you observed while playing or coding the game."
        )

    return True, "ok"


# ── Vagueness-check keyword sets ─────────────────────────────────────────────

_PLATFORM_HINTS = {
    "unity", "godot", "pygame", "phaser", "web", "browser", "mobile",
    "android", "ios", "pc", "canvas", "unreal", "construct", "rpgmaker",
    "streamlit", "javascript", "python", "steam", "xbox", "playstation",
}

_VERSION_HINTS = {
    "version", "v1", "v2", "v3", "v0", "update", "build", "patch",
    "release", "latest", "beta", "alpha", "2023", "2024", "2025",
}

_REPRO_HINTS = {
    "steps", "reproduce", "click", "press", "trigger", "when",
    "if i", "when i", "after i", "every time", "causes", "starts",
}

_FREQUENCY_HINTS = {
    "always", "sometimes", "randomly", "every", "occasionally", "often",
    "intermittent", "never", "only", "consistently", "reproducible",
    "happens",
}

_ERROR_HINTS = {
    "error", "exception", "traceback", "crash", "console", "log",
    "warning", "message", "output", "stacktrace", "stderr", "terminal",
}


def assess_vagueness(report: str) -> list[str]:
    """
    Soft assessment — called only after validate_report() passes.

    Scans the report for five categories of missing context. Returns a list
    of specific, actionable prompts that the user can add to their next report.
    An empty list means the report has sufficient detail.

    The agent continues even when gaps are found, but each gap reduces the
    confidence score via a penalty in _compute_confidence().
    """
    words = {w.lower().strip(".,!?\"'()[]") for w in report.split()}
    prompts: list[str] = []

    if not words.intersection(_PLATFORM_HINTS):
        prompts.append(
            "What platform or engine are you using? "
            "(e.g. Unity, Godot, Pygame, Streamlit, web browser)"
        )

    if not words.intersection(_VERSION_HINTS):
        prompts.append(
            "What version or build? "
            "(e.g. v1.2, Unity 2023, latest update, beta build)"
        )

    if not words.intersection(_REPRO_HINTS):
        prompts.append(
            "What are the exact steps to reproduce this? "
            "(e.g. 'Open game → click Submit → number changes')"
        )

    if not words.intersection(_FREQUENCY_HINTS):
        prompts.append(
            "How often does this happen? "
            "(always, sometimes, randomly, only on hard mode, etc.)"
        )

    if not words.intersection(_ERROR_HINTS):
        prompts.append(
            "Are there any error messages in the console or terminal? "
            "If so, paste the exact text."
        )

    return prompts
