# glitch_agent.py
# 8-step local agentic investigation workflow for AI Game Glitch Investigator.
# No external API key required.

import re
import time

from guardrails import assess_vagueness, validate_report
from logger_config import log_investigation, logger
from prompts import KNOWN_CATEGORIES
from retriever import GlitchRetriever

KB_PATH = "data/glitch_knowledge_base.txt"
TOTAL_STEPS = 8
HEADER_WIDTH = 48

# Confidence thresholds
CONFIDENCE_LOW_THRESHOLD = 0.40   # below this → status = "low_confidence"
RETRIEVAL_WEAK_THRESHOLD  = 0.10  # top_sim below this + unknown category → insufficient_info

HEDGING_PHRASES = [
    "unclear",
    "possibly",
    "might be",
    "cannot determine",
    "uncertain",
    "hard to say",
    "low confidence",
    "not enough information",
]


class GlitchAgent:
    def __init__(self, model: str = "local-rag-rule-agent"):
        self.model = model
        self.retriever = GlitchRetriever(KB_PATH)

        logger.info(
            "GlitchAgent initialized | model=%s | kb_entries=%d",
            self.model,
            len(self.retriever.bugs),
        )

    def investigate(self, report: str) -> dict:
        """
        Runs the full 8-step investigation workflow.
        This is the main diagnosis function.
        """

        result = {
            "status": "completed",
            "report": report,
            "guardrail_passed": False,
            "missing_details": [],
            "classification": "unknown",
            "retrieved_bugs": [],
            "retrieved_matches": [],
            "causes": [],
            "fix_steps": [],
            "self_check": "",
            "diagnosis": "",
            "category": "unknown",
            "confidence": 0.0,
            "error": None,
            "latency_ms": 0,
        }

        total_start = time.time()

        # Step 1: Validate bug report
        self._header(1, "Validate bug report")
        ok, reason = validate_report(report)

        if not ok:
            result["status"] = "needs_revision"
            result["error"] = reason
            result["confidence"] = 0.0
            result["category"] = "unknown"
            result["latency_ms"] = int((time.time() - total_start) * 1000)

            print(f"✗  {reason}")

            logger.warning("Rejected input: %s", reason)
            log_investigation(result)
            return result

        result["guardrail_passed"] = True
        word_count = len(report.split())
        print(f"✓  passed ({word_count} words)")

        # Step 2: Identify missing details
        self._header(2, "Identify missing details")
        missing = self._identify_missing_details(report)
        result["missing_details"] = missing

        if missing:
            print(f"⚠  {len(missing)} gap(s) noted")
            for gap in missing:
                print(f"           · {gap}")
        else:
            print("✓  report has sufficient detail")

        # Step 3: Classify glitch category locally
        self._header(3, "Classify glitch category")
        classification = self._classify_local(report)
        result["classification"] = classification
        result["category"] = classification
        print(f"✓  {classification}")

        # Step 4: Retrieve relevant knowledge base entries
        self._header(4, "Retrieve knowledge base entries")
        matches = self.retriever.retrieve(report, top_k=3)

        result["retrieved_matches"] = matches
        result["retrieved_bugs"] = [match.get("title", "?") for match in matches]

        top_sim = matches[0]["score"] if matches else 0.0

        print(f"✓  {len(matches)} match(es) | top score: {top_sim:.2f}")

        for i, match in enumerate(matches, 1):
            bar = self._bar(match["score"], width=8)
            title = match.get("title", "?")
            print(f"           [{i}] {bar} {match['score']:.2f}  {title}")

        # Step 5: Generate likely causes locally
        self._header(5, "Generate likely causes")

        raw_text = self._generate_local_diagnosis(report, classification, matches)
        result["diagnosis"] = raw_text

        causes, fix_steps, self_check = self._parse_investigation(raw_text)

        result["causes"] = causes
        result["fix_steps"] = fix_steps
        result["self_check"] = self_check

        print(f"✓  {len(causes)} cause(s) identified")

        # Step 6: Suggest debugging / fix steps
        self._header(6, "Suggest debugging / fix steps")
        print(f"✓  {len(fix_steps)} step(s) generated")

        # Step 7: Self-check
        self._header(7, "Self-check the answer")
        verdict = self._self_check_verdict(self_check)
        print(f"✓  {verdict}")

        if self_check:
            snippet = self_check[:110] + ("…" if len(self_check) > 110 else "")
            print(f"           · {snippet}")

        # Step 8: Score confidence
        self._header(8, "Score confidence")

        confidence = self._compute_confidence(
            top_sim=top_sim,
            word_count=word_count,
            response_text=raw_text,
            missing_details_count=len(missing),
            classification=classification,
        )

        result["confidence"] = confidence
        result["latency_ms"] = int((time.time() - total_start) * 1000)

        # Set status based on evidence quality — drives display and log filtering
        if top_sim < RETRIEVAL_WEAK_THRESHOLD and classification == "unknown":
            result["status"] = "insufficient_info"
            logger.warning(
                "Insufficient info: top_sim=%.2f classification=%s gaps=%d",
                top_sim, classification, len(missing),
            )
        elif confidence < CONFIDENCE_LOW_THRESHOLD:
            result["status"] = "low_confidence"
            logger.warning(
                "Low-confidence diagnosis: confidence=%.2f category=%s",
                confidence, classification,
            )
        # else status stays "completed"

        bar = self._bar(confidence, width=10)
        print(f"✓  {bar} {confidence:.0%} (total: {result['latency_ms']} ms)")

        log_investigation(result)
        return result

    def _identify_missing_details(self, report: str) -> list[str]:
        # Delegate entirely to guardrails so vagueness checks live in one place.
        return assess_vagueness(report)

    def _classify_local(self, report: str) -> str:
        report_lower = report.lower()

        keyword_rules = {
            "state_management": [
                "reset", "changes", "new number", "secret number", "state",
                "session", "click submit", "never win"
            ],
            "logic_inversion": [
                "backwards", "too high", "too low", "higher", "lower",
                "wrong hint", "hint"
            ],
            "type_mismatch": [
                "10", "9", "two-digit", "string", "integer", "compare",
                "comparison", "less than"
            ],
            "history_not_cleared": [
                "old guesses", "history", "previous game", "still showing"
            ],
            "score_calculation": [
                "score", "negative", "penalty", "points", "hard mode"
            ],
            "attempt_limit": [
                "attempt", "attempts", "limit", "keeps playing", "game over"
            ],
            "range_error": [
                "range", "difficulty", "1 to 100", "minimum", "maximum"
            ],
            "ui_not_updating": [
                "screen", "display", "not updating", "button", "ui"
            ],
            "graphics_glitch": [
                "texture", "flicker", "black", "render", "graphics"
            ],
            "physics_bug": [
                "floor", "fall", "collision", "collider", "physics"
            ],
            "save_load_bug": [
                "save", "load", "inventory", "checkpoint"
            ],
            "performance_issue": [
                "fps", "lag", "slow", "frame rate", "performance"
            ],
            "networking_bug": [
                "disconnect", "multiplayer", "server", "lobby", "network"
            ],
            "audio_bug": [
                "sound", "audio", "music", "volume"
            ],
        }

        best_category = "unknown"
        best_score = 0

        for category, keywords in keyword_rules.items():
            score = sum(1 for keyword in keywords if keyword in report_lower)

            if score > best_score:
                best_score = score
                best_category = category

        if best_category in KNOWN_CATEGORIES:
            return best_category

        return "unknown"

    def _generate_local_diagnosis(
        self,
        report: str,
        classification: str,
        matches: list[dict],
    ) -> str:
        report_lower = report.lower()

        causes = []
        fixes = []

        if matches:
            top_match = matches[0]

            top_cause = top_match.get("cause")
            top_solution = top_match.get("solution")

            if top_cause:
                causes.append(top_cause)

            if top_solution:
                fixes.append(top_solution)

        if "reset" in report_lower or "changes" in report_lower or "secret number" in report_lower:
            causes.append(
                "The target value or game state may be recreated on every button click instead of being stored persistently."
            )
            fixes.append(
                "Store the secret number in session state or persistent game state so it does not reset after each guess."
            )

        if "backwards" in report_lower or "too high" in report_lower or "too low" in report_lower:
            causes.append(
                "The comparison logic for hints may be inverted, causing high guesses and low guesses to display the wrong message."
            )
            fixes.append(
                "Check the conditional branches for guess > target and guess < target, then swap the hint messages if needed."
            )

        if "two-digit" in report_lower or "10" in report_lower or "string" in report_lower:
            causes.append(
                "The game may be comparing numbers as strings instead of integers, which can break two-digit comparisons."
            )
            fixes.append(
                "Convert user input to an integer before comparison and validate invalid numeric input."
            )

        if "history" in report_lower or "old guesses" in report_lower:
            causes.append(
                "The guess history may not be cleared when a new game starts."
            )
            fixes.append(
                "Reset the history list when initializing a new game state."
            )

        if "score" in report_lower or "negative" in report_lower or "penalty" in report_lower:
            causes.append(
                "The score update formula may apply too large of a penalty or subtract points multiple times."
            )
            fixes.append(
                "Review the scoring formula and clamp the minimum score if negative values are not intended."
            )

        if "floor" in report_lower or "collision" in report_lower:
            causes.append(
                "The player may be spawning below a collider or the floor collision mesh may be missing."
            )
            fixes.append(
                "Inspect collision meshes, spawn position, and checkpoint restore coordinates."
            )

        if "fps" in report_lower or "lag" in report_lower or "frame rate" in report_lower:
            causes.append(
                "The game may be doing expensive work every frame or loading too many assets at once."
            )
            fixes.append(
                "Profile the game loop, reduce unnecessary updates, and optimize asset loading."
            )

        if not causes:
            causes.append(
                "No strong match was found, so the issue may need more reproduction details."
            )

        if not fixes:
            fixes.append(
                "Add platform, engine, exact reproduction steps, and any error messages to improve the diagnosis."
            )

        # Remove duplicates while keeping order
        causes = list(dict.fromkeys(causes))[:3]
        fixes = list(dict.fromkeys(fixes))[:3]

        top_score = matches[0].get("score", 0.0) if matches else 0.0
        if top_score >= 0.35 and classification != "unknown":
            confidence_start = "High confidence"
        elif top_score >= 0.10 or classification != "unknown":
            confidence_start = "Moderate confidence"
        else:
            confidence_start = "Low confidence"

        return f"""LIKELY CAUSES:
{chr(10).join(f"- {cause}" for cause in causes)}

DEBUGGING STEPS:
{chr(10).join(f"{i}. {fix}" for i, fix in enumerate(fixes, 1))}

SELF-CHECK:
{confidence_start} — This diagnosis is based on retrieved knowledge-base matches and keyword evidence from the bug report.
"""

    def _parse_investigation(self, text: str) -> tuple[list[str], list[str], str]:
        causes = []
        fix_steps = []
        self_check_parts = []
        current_section = None

        for line in text.splitlines():
            stripped = line.strip()

            if not stripped:
                continue

            upper = stripped.upper()

            if "LIKELY CAUSES" in upper:
                current_section = "causes"
                continue

            if (
                "DEBUGGING STEPS" in upper
                or "FIX STEPS" in upper
                or "SUGGESTED FIX" in upper
            ):
                current_section = "fix_steps"
                continue

            if "SELF-CHECK" in upper or "SELF CHECK" in upper:
                current_section = "self_check"
                continue

            if current_section == "causes":
                clean = re.sub(r"^[-*•·\d]+[.):\s]*", "", stripped).strip()
                if clean:
                    causes.append(clean)

            elif current_section == "fix_steps":
                clean = re.sub(r"^\d+[.):\s]+", "", stripped).strip()
                if clean:
                    fix_steps.append(clean)

            elif current_section == "self_check":
                self_check_parts.append(stripped)

        return causes, fix_steps, " ".join(self_check_parts).strip()

    def _compute_confidence(
        self,
        top_sim: float,
        word_count: int,
        response_text: str,
        missing_details_count: int = 0,
        classification: str = "unknown",
    ) -> float:
        """
        Confidence is earned, not given.  No base bonus.

        Signals (max 1.0 before penalties):
          retrieval_signal  50% — scaled TF-IDF score; 0.25 raw → full credit
          clarity_signal    30% — report length, saturates at 30 words

        Penalties (all subtractive):
          hedging_penalty          −0.15  if diagnosis text signals uncertainty
          missing_detail_penalty   −0.04 per gap, capped at −0.20
          unknown_class_penalty    −0.15  if keyword classifier found no category
          weak_retrieval_penalty   −0.10  if top_sim is below 0.10
        """
        # TF-IDF cosine scores are small by nature. Dividing by 0.25 means a
        # score of 0.25 earns full retrieval credit; below that it scales linearly.
        retrieval_signal = min(top_sim / 0.25, 1.0)
        clarity_signal = min(word_count / 30.0, 1.0)

        is_hedging = any(phrase in response_text.lower() for phrase in HEDGING_PHRASES)
        hedging_penalty        = 0.15 if is_hedging else 0.0
        missing_detail_penalty = min(missing_details_count * 0.04, 0.20)
        unknown_class_penalty  = 0.15 if classification == "unknown" else 0.0
        weak_retrieval_penalty = 0.10 if top_sim < 0.10 else 0.0

        raw_score = (
            0.50 * retrieval_signal
            + 0.30 * clarity_signal
            - hedging_penalty
            - missing_detail_penalty
            - unknown_class_penalty
            - weak_retrieval_penalty
        )

        return round(max(0.0, min(1.0, raw_score)), 2)

    @staticmethod
    def _self_check_verdict(self_check: str) -> str:
        check_lower = self_check.lower()

        if "high confidence" in check_lower:
            return "High confidence"

        if "moderate confidence" in check_lower:
            return "Moderate confidence"

        return "Low confidence"

    @staticmethod
    def _header(step_number: int, label: str) -> None:
        prefix = f"[Step {step_number}/{TOTAL_STEPS}] {label} "
        dots = "·" * max(2, HEADER_WIDTH - len(prefix))
        print(f"{prefix}{dots} ", end="", flush=True)

    @staticmethod
    def _bar(value: float, width: int = 10) -> str:
        filled = round(value * width)
        return "█" * filled + "░" * (width - filled)