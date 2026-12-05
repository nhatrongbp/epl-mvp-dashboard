"""Read-only smoke test.

Usage:
    venv\\Scripts\\python vote\\tool\\smoke_test.py

It discovers current polls and performs an anonymous preflight (auth +
subscribe + feedback) for each open poll.  It never sends a vote.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.stdout.reconfigure(encoding="utf-8")

import discovery  # noqa: E402
import monterosa  # noqa: E402


def main() -> int:
    result = discovery.discover_polls()
    polls = result.get("polls") or []
    print(
        f"scanned {result.get('event_count', 0)} events in "
        f"{result.get('elapsed', 0)}s; {len(polls)} poll(s)"
    )
    for error in result.get("errors") or []:
        print(f"  scan warning: {error}")

    failures = 0
    for poll in polls:
        counts = poll.get("counts") or {}
        print(
            f"- {poll.get('status', 'unknown'):8s} "
            f"event={poll.get('event_id')} poll={poll.get('poll_id')} "
            f"total={counts.get('total')} source={counts.get('source')} "
            f"question={poll.get('question') or poll.get('event_name')}"
        )
        if poll.get("status") not in ("open", "extra"):
            continue
        preflight = monterosa.preflight(
            poll["event_id"], poll.get("poll_id"), timeout=10
        )
        if preflight.get("ok"):
            feedback = preflight.get("feedback") or {}
            print(
                f"    preflight OK in {preflight.get('elapsed')}s "
                f"votes={feedback.get('votes')} total={feedback.get('total')}"
            )
        else:
            failures += 1
            print(
                f"    preflight FAILED: "
                f"{preflight.get('error') or 'no feedback'}"
            )
    print(json.dumps({"poll_count": len(polls)}, ensure_ascii=False))
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
