"""Parser tests using frames captured from the live Monterosa endpoint."""

from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

TOOL_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(TOOL_DIR))

import config  # noqa: E402
import discovery  # noqa: E402
import monterosa  # noqa: E402
from utils import percent  # noqa: E402


POLL_FRAME = (
    "p-e10d4851-47e9-4ac3-bcb3-199b84cd28f2/p/1740756548/485511"
    "|1784630124|28800000|Q|A0:A1:A2:A3:A4:A5:A6:A7:A8:A9"
    "|6d4cda94-2773-4fc0-8a48-89f09e28a27a|0|1|1|1"
)
FEEDBACK_FRAME = (
    "p-e10d4851-47e9-4ac3-bcb3-199b84cd28f2/fb/1740756548/485511"
    "|0|regular:27|4:2:20:0:0:1:0:0:0:0|1740756548"
)


def make_create_frame() -> str:
    payload = {
        "type": "poll",
        "content_type": "motm-element",
        "fixed": True,
        "id": "6d4cda94-2773-4fc0-8a48-89f09e28a27a",
        "published_at": 1784630124,
        "updated_at": 1784630117,
        "duration": 28800000,
        "custom_fields": {
            "all": {"teamA": "Tottenham Hotspur", "teamB": "Everton"}
        },
        "data": {
            "id": 485511,
            "question": {
                "all": {"text": "Player of the Match: Tottenham Hotspur v Everton"}
            },
            "options": {
                "all": [
                    {
                        "text": "Destiny Udogie",
                        "team": "Tottenham Hotspur",
                        "position": "Defender",
                        "playerId": "487053",
                    },
                    {
                        "text": "Pedro Porro Sauceda",
                        "team": "Tottenham Hotspur",
                        "position": "Defender",
                        "playerId": "441164",
                    },
                    {
                        "text": "James Garner",
                        "team": "Everton",
                        "position": "Midfielder",
                        "playerId": "232928",
                    },
                ]
            },
            "requires_validated_user": False,
            "min_options_per_vote": 1,
            "max_options_per_vote": 1,
            "max_votes_per_user": 1,
            "max_votes_per_option": 1,
        },
    }
    return (
        "l-e10d4851-47e9-4ac3-bcb3-199b84cd28f2/create/1740756548/"
        + json.dumps(payload, ensure_ascii=False)
        + "\x00p-e10d4851-47e9-4ac3-bcb3-199b84cd28f2/eoc/1740756548/\x00"
    )


class FrameParserTests(unittest.TestCase):
    def test_split_frames(self):
        combined = POLL_FRAME + "\x00" + FEEDBACK_FRAME + "\x00"
        parts = monterosa.split_frames(combined)
        self.assertEqual(len(parts), 2)
        self.assertEqual(monterosa.frame_kind(parts[0]), "poll")
        self.assertEqual(monterosa.frame_kind(parts[1]), "fb")

    def test_parse_poll_frame(self):
        meta = monterosa.parse_poll_frame(POLL_FRAME)
        self.assertIsNotNone(meta)
        self.assertEqual(meta["poll_id"], 485511)
        self.assertEqual(meta["start_at"], 1784630124)
        self.assertEqual(meta["duration"], 28800000)
        self.assertEqual(meta["element_uuid"], "6d4cda94-2773-4fc0-8a48-89f09e28a27a")
        self.assertEqual(meta["option_count"], 10)

    def test_parse_feedback_frame(self):
        feedback = monterosa.parse_feedback_frame(FEEDBACK_FRAME)
        self.assertIsNotNone(feedback)
        self.assertEqual(feedback["poll_id"], 485511)
        self.assertEqual(feedback["votes"], [4, 2, 20, 0, 0, 1, 0, 0, 0, 0])
        self.assertEqual(feedback["voters"], 27)
        self.assertEqual(feedback["total"], 27)
        self.assertEqual(feedback["revision"], 1740756548)

    def test_parse_feedback_from_batched_message(self):
        parts = monterosa.split_frames(
            POLL_FRAME + "\x00" + FEEDBACK_FRAME + "\x00"
        )
        feedback = next(
            (
                monterosa.parse_feedback_frame(part)
                for part in parts
                if monterosa.parse_feedback_frame(part)
            ),
            None,
        )
        self.assertEqual(feedback["total"], 27)

    def test_parse_create_frame_with_trailing_data(self):
        create = monterosa.parse_create_frame(make_create_frame())
        self.assertIsNotNone(create)
        self.assertEqual(create["poll_id"], 485511)
        self.assertEqual(create["question"], "Player of the Match: Tottenham Hotspur v Everton")
        self.assertEqual(create["team_a"], "Tottenham Hotspur")
        self.assertEqual(
            [option["name"] for option in create["options"]],
            ["Destiny Udogie", "Pedro Porro Sauceda", "James Garner"],
        )
        self.assertEqual(create["element_uuid"], "6d4cda94-2773-4fc0-8a48-89f09e28a27a")

    def test_vote_frame(self):
        frame = monterosa.build_vote_frame(
            "e10d4851-47e9-4ac3-bcb3-199b84cd28f2", 485511, 3, 1
        )
        # Current widget/SDK format: pollId|option:count|.  There is no
        # numeric element id in the vote body.
        self.assertRegex(
            frame,
            r"^p-e10d4851-47e9-4ac3-bcb3-199b84cd28f2/v/\d+/485511\|3:1\|$",
        )
        self.assertNotIn("|1:3:1|", frame)


class StatusTests(unittest.TestCase):
    def make_poll(self, start_at=1_000, duration=600, extra_time=120):
        return {
            "event_id": "evt",
            "poll_id": 1,
            "question": "test",
            "options": [
                {"index": 1, "name": "A", "team": "X", "position": ""},
                {"index": 2, "name": "B", "team": "Y", "position": ""},
            ],
            "start_at": start_at,
            "duration": duration,
            "end_at": start_at + duration,
            "extra_time": extra_time,
            "history_counts": None,
            "live": None,
        }

    def test_open_status(self):
        poll = discovery.finalise_poll(self.make_poll(), at_ts=1_300)
        self.assertEqual(poll["status"], "open")

    def test_extra_time_status(self):
        poll = discovery.finalise_poll(self.make_poll(), at_ts=1_650)
        self.assertEqual(poll["status"], "extra")

    def test_closed_status(self):
        poll = discovery.finalise_poll(self.make_poll(), at_ts=1_800)
        self.assertEqual(poll["status"], "closed")

    def test_percent(self):
        self.assertEqual(percent(1, 3), 33.3)
        self.assertEqual(percent(0, 0), 0.0)

    def test_test_poll_heuristic(self):
        self.assertTrue(
            config.is_test_poll(
                {
                    "event_id": "e10d4851-47e9-4ac3-bcb3-199b84cd28f2",
                    "poll_id": 485511,
                    "event_name": "share image test",
                }
            )
        )
        self.assertFalse(
            config.is_test_poll(
                {
                    "event_id": "0f8cdc50-e1d5-4bd1-8cd3-8cfc84fc0632",
                    "poll_id": 571030,
                    "event_name": "MOTM: Chelsea vs Liverpool",
                }
            )
        )


class HistoryTests(unittest.TestCase):
    def test_parse_history_event(self):
        history = {
            "config": {
                "id": "evt",
                "name": "MOTM: A vs B",
                "start_at": 1000,
                "end_at": 1600,
                "extra_time": 120,
                "duration": 600,
            },
            "timeline": [
                {
                    "id": "element-uuid",
                    "version": 3,
                    "updated_at_iso": "2026-12-05T00:00:00Z",
                    "custom_fields": {
                        "all": {"teamA": "A", "teamB": "B"}
                    },
                    "data": {
                        "id": 991,
                        "question": {"all": {"text": "Player of the Match"}},
                        "options": {
                            "all": [
                                {"text": "Alpha", "team": "A", "position": "MID"},
                                {"text": "Beta", "team": "B", "position": "DEF"},
                            ]
                        },
                        "results": [
                            {"votes": 30, "percentage": 75},
                            {"votes": 10, "percentage": 25},
                        ],
                        "results_per_source": [
                            {
                                "source": "regular",
                                "voters": 40,
                                "results": [
                                    {"votes": 30, "percentage": 75},
                                    {"votes": 10, "percentage": 25},
                                ],
                            }
                        ],
                    },
                }
            ],
        }
        polls = discovery.parse_history_event(
            "evt", {"name": "MOTM: A vs B"}, history
        )
        self.assertEqual(len(polls), 1)
        poll = polls[0]
        self.assertEqual(poll["poll_id"], 991)
        self.assertEqual(poll["history_counts"]["total"], 40)
        self.assertEqual(poll["history_counts"]["votes"], [30, 10])
        finalised = discovery.finalise_poll(poll, at_ts=1200)
        self.assertEqual(finalised["status"], "open")
        self.assertEqual(finalised["counts"]["percentages"], [75.0, 25.0])


if __name__ == "__main__":
    unittest.main()
