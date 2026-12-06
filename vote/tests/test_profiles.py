"""Tests for the client profile registry (no network access)."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

TOOL_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(TOOL_DIR))

import config  # noqa: E402
import profiles  # noqa: E402


class ProfileRegistryTests(unittest.TestCase):
    def test_defaults_are_unique_and_valid(self) -> None:
        items = profiles.default_profiles()
        self.assertGreater(len(items), 0)
        ids = [item.id for item in items]
        self.assertEqual(len(ids), len(set(ids)))
        for item in items:
            profiles.validate_profile(item)

    def test_baseline_keeps_current_behaviour(self) -> None:
        baseline = profiles.baseline_profile()
        self.assertEqual(baseline.id, profiles.BASELINE_PROFILE_ID)
        self.assertEqual(baseline.tier, "raw")
        self.assertEqual(baseline.ua, config.DEFAULT_UA)
        self.assertEqual(baseline.handshake_ua, "")
        self.assertEqual(baseline.extra_headers, {})
        self.assertEqual(baseline.origin, config.WS_ORIGIN)

    def test_all_tiers_present(self) -> None:
        tiers = {item.tier for item in profiles.default_profiles()}
        self.assertEqual(tiers, set(profiles.TIERS))

    def test_curl_profiles_have_impersonation(self) -> None:
        items = [
            item
            for item in profiles.default_profiles()
            if item.tier == "curl"
        ]
        self.assertGreater(len(items), 0)
        for item in items:
            self.assertTrue(item.tls_impersonate, item.id)

    def test_browser_profiles_are_valid(self) -> None:
        items = [
            item
            for item in profiles.default_profiles()
            if item.tier == "browser"
        ]
        self.assertGreater(len(items), 0)
        for item in items:
            self.assertIn(item.browser, profiles.BROWSER_KINDS, item.id)
            if item.browser == "chromium":
                self.assertIn(
                    item.channel,
                    (None, *profiles.CHROMIUM_CHANNELS),
                    item.id,
                )
            else:
                self.assertIsNone(item.channel, item.id)

    def test_validate_rejects_missing_ua(self) -> None:
        with self.assertRaises(ValueError):
            profiles.validate_profile(
                profiles.ClientProfile(
                    id="bad-raw",
                    label="Bad raw",
                    tier="raw",
                    ua=None,
                )
            )

    def test_validate_rejects_unknown_tier(self) -> None:
        with self.assertRaises(ValueError):
            profiles.validate_profile(
                profiles.ClientProfile(
                    id="bad-tier",
                    label="Bad tier",
                    tier="magic",
                    ua="x",
                )
            )

    def test_validate_rejects_curl_without_impersonation(self) -> None:
        with self.assertRaises(ValueError):
            profiles.validate_profile(
                profiles.ClientProfile(
                    id="bad-curl",
                    label="Bad curl",
                    tier="curl",
                )
            )

    def test_validate_rejects_bad_browser(self) -> None:
        with self.assertRaises(ValueError):
            profiles.validate_profile(
                profiles.ClientProfile(
                    id="bad-browser",
                    label="Bad browser",
                    tier="browser",
                    browser="netscape",
                )
            )

    def test_validate_rejects_channel_on_non_chromium(self) -> None:
        with self.assertRaises(ValueError):
            profiles.validate_profile(
                profiles.ClientProfile(
                    id="bad-firefox",
                    label="Bad firefox",
                    tier="browser",
                    browser="firefox",
                    channel="chrome",
                )
            )

    def test_pick_profile_is_round_robin(self) -> None:
        items = profiles.default_profiles()[:3]
        picked = [profiles.pick_profile(items, index).id for index in range(5)]
        self.assertEqual(
            picked,
            [items[0].id, items[1].id, items[2].id, items[0].id, items[1].id],
        )

    def test_profiles_for_tiers_filters(self) -> None:
        raw = profiles.profiles_for_tiers(["raw"])
        self.assertGreater(len(raw), 0)
        self.assertTrue(all(item.tier == "raw" for item in raw))
        browser = profiles.profiles_for_tiers(["browser"])
        self.assertGreater(len(browser), 0)
        self.assertTrue(all(item.tier == "browser" for item in browser))

    def test_availability_shape(self) -> None:
        info = profiles.availability()
        self.assertIn("curl_cffi", info)
        self.assertIn("playwright", info)
        self.assertIn("browsers", info)
        self.assertIn("chrome", info["browsers"])
        self.assertIn("msedge", info["browsers"])
        available, reason = profiles.profile_availability(
            profiles.baseline_profile()
        )
        self.assertTrue(available)
        self.assertEqual(reason, "")

    def test_to_dict_contains_identity(self) -> None:
        data = profiles.baseline_profile().to_dict()
        self.assertEqual(data["id"], profiles.BASELINE_PROFILE_ID)
        self.assertEqual(data["tier"], "raw")
        self.assertIn("extra_headers", data)


@unittest.skipUnless(
    profiles.availability()["curl_cffi"], "curl_cffi not installed"
)
class CurlPresetTests(unittest.TestCase):
    def test_aliases_resolve_to_installed_presets(self) -> None:
        from typing import get_args

        from curl_cffi.requests.impersonate import (
            REAL_TARGET_MAP,
            BrowserTypeLiteral,
        )

        supported = set(get_args(BrowserTypeLiteral))
        for alias in ("chrome", "edge", "safari", "safari_ios", "firefox"):
            resolved = profiles.resolve_curl_impersonate(alias)
            self.assertIn(resolved, supported)
            self.assertEqual(resolved, REAL_TARGET_MAP.get(alias, alias))

    def test_unknown_version_falls_back_to_same_family(self) -> None:
        for value, family in (
            ("chrome999", "chrome"),
            ("safari999", "safari"),
            ("firefox999", "firefox"),
            ("safari_ios999", "safari_ios"),
        ):
            self.assertEqual(
                profiles.resolve_curl_impersonate(value),
                profiles.resolve_curl_impersonate(family),
                value,
            )

    def test_unknown_family_is_rejected(self) -> None:
        with self.assertRaises(ValueError):
            profiles.resolve_curl_impersonate("netscape42")

    def test_empty_preset_is_rejected(self) -> None:
        with self.assertRaises(ValueError):
            profiles.resolve_curl_impersonate(None)
        with self.assertRaises(ValueError):
            profiles.resolve_curl_impersonate("")


class ProfileFileTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "profiles.local.json"

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def _write(self, payload: object) -> None:
        self.path.write_text(
            json.dumps(payload, ensure_ascii=False), encoding="utf-8"
        )

    def test_missing_file_returns_defaults(self) -> None:
        items = profiles.load_profiles(self.path)
        self.assertEqual(
            [item.id for item in items],
            [item.id for item in profiles.default_profiles()],
        )

    def test_partial_override_keeps_defaults(self) -> None:
        self._write(
            {
                "profiles": [
                    {
                        "id": profiles.BASELINE_PROFILE_ID,
                        "label": "Custom baseline",
                        "enabled": False,
                    }
                ]
            }
        )
        items = profiles.load_profiles(self.path)
        baseline = next(
            item for item in items if item.id == profiles.BASELINE_PROFILE_ID
        )
        self.assertEqual(baseline.label, "Custom baseline")
        self.assertFalse(baseline.enabled)
        self.assertEqual(baseline.ua, config.DEFAULT_UA)

    def test_new_profile_is_accepted(self) -> None:
        self._write(
            [
                {
                    "id": "t0-custom",
                    "label": "T0 custom",
                    "tier": "raw",
                    "ua": "Custom UA",
                }
            ]
        )
        items = profiles.load_profiles(self.path)
        custom = profiles.get_profile("t0-custom", items)
        self.assertEqual(custom.ua, "Custom UA")
        self.assertEqual(custom.origin, config.WS_ORIGIN)

    def test_unknown_field_is_rejected(self) -> None:
        self._write(
            [
                {
                    "id": profiles.BASELINE_PROFILE_ID,
                    "label": "X",
                    "typo_field": True,
                }
            ]
        )
        with self.assertRaises(ValueError):
            profiles.load_profiles(self.path)

    def test_duplicate_id_is_rejected(self) -> None:
        self._write(
            [
                {"id": "t0-dup", "label": "A", "tier": "raw", "ua": "a"},
                {"id": "t0-dup", "label": "B", "tier": "raw", "ua": "b"},
            ]
        )
        with self.assertRaises(ValueError):
            profiles.load_profiles(self.path)

    def test_invalid_new_profile_is_rejected(self) -> None:
        self._write(
            [{"id": "t0-no-ua", "label": "No UA", "tier": "raw"}]
        )
        with self.assertRaises(ValueError):
            profiles.load_profiles(self.path)

    def test_invalid_json_is_rejected(self) -> None:
        self.path.write_text("{not json", encoding="utf-8")
        with self.assertRaises(ValueError):
            profiles.load_profiles(self.path)


if __name__ == "__main__":
    unittest.main()
