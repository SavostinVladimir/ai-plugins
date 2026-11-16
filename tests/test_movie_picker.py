"""Observable persistence behavior for the standalone Movie Picker skill."""

import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch


SCRIPT = Path(__file__).resolve().parents[1] / "skills/movie-picker/scripts/library.py"
SPEC = importlib.util.spec_from_file_location("movie_picker_library", SCRIPT)
storage = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(storage)


class MovieLibraryTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name)
        self.library = storage.Library(self.base / "library")
        self.library.init()
        self.session = self.new_session()

    def new_session(self):
        return self.library.save_session({"request_summary": "Choose a film for tonight."})["session"]["id"]

    def save_movie(self, **changes):
        return self.library.save_title({
            "title": "Example Film", "kind": "movie", "year": 2020,
            "user_rating": 8, **changes,
        }, self.session)

    def test_new_card_then_corrections_remain_one_addition(self):
        first = self.save_movie(impression="Enjoyed the dialogue.")
        title_id = first["card"]["id"]
        self.assertEqual(first["change_kind"], "added")
        self.library.save_title({"id": title_id, "user_rating": 9}, self.session)
        result = self.library.summary(self.session)
        self.assertEqual(result["counts"], {"added": 1, "updated": 0})
        self.assertEqual(result["added"][0]["user_rating"], 9)
        self.assertEqual(result["added"][0]["impression"], "Enjoyed the dialogue.")

    def test_existing_card_is_an_update_in_a_new_session(self):
        title_id = self.save_movie()["card"]["id"]
        session = self.new_session()
        self.library.save_title({"id": title_id, "user_rating": 6.5}, session)
        summary = self.library.summary(session)
        self.assertEqual(summary["counts"], {"added": 0, "updated": 1})
        self.assertEqual(summary["updated"][0]["user_rating"], 6.5)

    def test_repeated_feedback_is_not_a_change(self):
        card = self.save_movie()["card"]
        session = self.new_session()
        result = self.library.save_title({"id": card["id"], "user_rating": 8}, session)
        self.assertEqual(result["change_kind"], "unchanged")
        self.assertEqual(result["card"]["updated_at"], card["updated_at"])
        self.assertIsNone(result["session_recorded"])
        self.assertEqual(self.library.summary(session)["counts"], {"added": 0, "updated": 0})

    def test_seasons_merge_without_inventing_an_overall_rating(self):
        result = self.library.save_title({
            "title": "Example Series", "year": 2021, "kind": "series",
            "season_feedback": [
                {"season": 1, "user_rating": 9, "impression": "Strong characters."},
                {"season": 2, "user_rating": 6},
            ],
        }, self.session)
        title_id = result["card"]["id"]
        changed = self.library.save_title({
            "id": title_id, "season_feedback": [{"season": 2, "impression": "Slow ending."}],
        }, self.session)["card"]
        self.assertIsNone(changed["user_rating"])
        self.assertEqual([s["user_rating"] for s in changed["season_feedback"]], [9, 6])
        self.assertEqual(changed["season_feedback"][0]["impression"], "Strong characters.")
        self.library.save_title({"id": title_id, "user_rating": 7}, self.session)
        self.assertEqual(self.library.summary(self.session)["added"][0]["user_rating"], 7)

    def test_aliases_deduplicate_but_different_release_years_do_not(self):
        first = self.save_movie(aliases=["Alternative Name"])["card"]["id"]
        alias = self.save_movie(title=" alternative  name ", user_rating=7)
        self.assertEqual(alias["card"]["id"], first)
        remake = self.save_movie(year=2030)
        self.assertNotEqual(remake["card"]["id"], first)
        with self.assertRaisesRegex(ValueError, "Ambiguous"):
            self.save_movie(year=None)
        self.assertEqual(len(self.library.cards()), 2)

    def test_invalid_feedback_never_creates_cards_or_counts(self):
        for value in (-1, 11, True, float("nan"), "8"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                self.save_movie(user_rating=value)
        with self.assertRaises(ValueError):
            self.save_movie(aliases=None)
        with self.assertRaises(ValueError):
            self.save_movie(season_feedback=[{"season": 1, "user_rating": 8}])
        self.assertEqual(self.library.cards(), [])
        self.assertEqual(self.library.summary(self.session)["counts"], {"added": 0, "updated": 0})

    def test_identity_collisions_and_path_traversal_are_rejected(self):
        first = self.save_movie()["card"]
        other = self.save_movie(title="Another Work")["card"]
        with self.assertRaisesRegex(ValueError, "another card"):
            self.library.save_title({"id": other["id"], "title": first["title"]}, self.session)
        with self.assertRaises(ValueError):
            self.library.save_title({"id": "../outside", "user_rating": 1}, self.session)
        with self.assertRaises(FileNotFoundError):
            self.library.save_title({"title": "New", "kind": "movie"}, "missing-session")
        self.assertEqual(len(self.library.cards()), 2)

    def test_missing_corrupt_and_stale_indexes_recover_from_cards(self):
        first = self.save_movie()["card"]
        index_path = self.library.root / "index.json"
        for content in (None, "not JSON", '{"schema_version": 1, "titles": []}'):
            with self.subTest(content=content):
                if content is None:
                    index_path.unlink()
                else:
                    index_path.write_text(content)
                context = self.library.context()
                self.assertEqual(context["index"]["titles"][0]["id"], first["id"])
                self.assertEqual(context["index"]["titles"][0]["user_rating"], 8)

    def test_profile_updates_keep_unrelated_preferences_and_scores(self):
        self.save_movie()
        preferences = [{"id": "p1", "statement": "Prefer completed series.", "scope": "series"}]
        self.library.save_profile({"explicit_preferences": preferences})
        hypotheses = [{"id": "h1", "statement": "May enjoy witty dialogue.", "confidence": "low"}]
        profile = self.library.save_profile({"hypotheses": hypotheses})["profile"]
        self.assertEqual(profile["explicit_preferences"], preferences)
        self.assertEqual(self.library.cards()[0]["user_rating"], 8)
        profile = self.library.save_profile({"hypotheses": []})["profile"]
        self.assertEqual(profile["explicit_preferences"], preferences)

    def test_saving_recommendations_and_a_choice_does_not_create_cards(self):
        patch_data = {
            "id": self.session, "state": "selected",
            "rounds": [{"number": 1, "recommendations": [{"title": "Suggested Only", "year": 2023}],
                        "favorites": ["Suggested Only"], "choice": "Suggested Only"}],
        }
        self.library.save_session(patch_data)
        self.assertEqual(self.library.cards(), [])
        self.assertEqual(self.library.summary(self.session)["counts"], {"added": 0, "updated": 0})

    def test_memory_patches_preserve_managed_changes_and_previous_fields(self):
        self.save_movie()
        self.library.save_session({"id": self.session, "process_notes": ["Asked one repeated question."]})
        self.library.save_session({"id": self.session, "state": "ended_without_choice"})
        stored = storage.read_json(self.library.record_path("sessions", self.session))
        self.assertEqual(stored["process_notes"], ["Asked one repeated question."])
        self.assertEqual(len(stored["catalog_changes"]), 1)
        with self.assertRaises(ValueError):
            self.library.save_session({"id": self.session, "catalog_changes": []})

    def test_failed_card_write_does_not_announce_or_count_success(self):
        original = storage.write_json

        def fail_card(path, value):
            if path.parent.name == "titles":
                raise PermissionError("Card directory is read-only.")
            return original(path, value)

        with patch.object(storage, "write_json", side_effect=fail_card):
            with self.assertRaises(PermissionError):
                self.save_movie()
        self.assertEqual(self.library.cards(), [])
        self.assertEqual(self.library.summary(self.session)["counts"]["added"], 0)

    def test_index_failure_reports_partial_success_without_losing_feedback(self):
        original = storage.write_json

        def fail_index(path, value):
            if path.name == "index.json":
                raise PermissionError("Index is read-only.")
            return original(path, value)

        with patch.object(storage, "write_json", side_effect=fail_index):
            result = self.save_movie()
        self.assertTrue(result["card_saved"])
        self.assertFalse(result["index_saved"])
        self.assertTrue(result["session_recorded"])
        self.assertTrue(result["warnings"])
        self.assertEqual(self.library.summary(self.session)["counts"]["added"], 1)
        self.assertEqual(self.library.context()["index"]["titles"][0]["user_rating"], 8)

    def test_session_failure_reports_incomplete_accounting_but_keeps_card(self):
        original = storage.write_json

        def fail_session(path, value):
            if path.parent.name == "sessions":
                raise PermissionError("Session directory is read-only.")
            return original(path, value)

        with patch.object(storage, "write_json", side_effect=fail_session):
            result = self.save_movie()
        self.assertTrue(result["card_saved"])
        self.assertFalse(result["session_recorded"])
        self.assertTrue(result["warnings"])
        self.assertEqual(self.library.cards()[0]["user_rating"], 8)

    def test_atomic_replace_failure_preserves_previous_file(self):
        path = self.library.root / "profile.json"
        before = path.read_bytes()
        with patch.object(storage.os, "replace", side_effect=PermissionError("Replace denied.")):
            with self.assertRaises(PermissionError):
                self.library.save_profile({"explicit_preferences": []})
        self.assertEqual(path.read_bytes(), before)
        self.assertEqual(list(self.library.root.glob(".profile.json.*")), [])

    def test_missing_reference_is_not_reported_as_a_complete_summary(self):
        card = self.save_movie()["card"]
        self.library.record_path("titles", card["id"]).unlink()
        summary = self.library.summary(self.session)
        self.assertFalse(summary["complete"])
        self.assertTrue(summary["warnings"])
        self.assertEqual(summary["counts"]["added"], 0)

    def test_cli_configuration_and_new_processes_share_the_same_library(self):
        config = self.base / "config.toml"
        config.write_text('library_path = ""\n')
        command = [sys.executable, str(SCRIPT), "--config", str(config)]
        result = subprocess.run(command + ["context"], capture_output=True, text=True)
        self.assertEqual(result.returncode, 1)
        self.assertFalse(json.loads(result.stdout)["ok"])
        chosen = self.base / 'chosen "library"'
        result = subprocess.run(command + ["configure", str(chosen)], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        data_file = self.base / "session.json"
        data_file.write_text(json.dumps({"request_summary": "A comedy for tonight."}))
        created = subprocess.run(command + ["save-session", "--input", str(data_file)], capture_output=True, text=True)
        session_id = json.loads(created.stdout)["session"]["id"]
        data_file.write_text(json.dumps({"title": "Example", "year": 2020, "kind": "movie", "user_rating": 8}))
        saved = subprocess.run(command + ["save-title", "--session", session_id, "--input", str(data_file)], capture_output=True, text=True)
        self.assertTrue(json.loads(saved.stdout)["card_saved"])
        saved_card = json.loads(saved.stdout)["card"]
        shown = subprocess.run(command + ["show-title", saved_card["id"]], capture_output=True, text=True)
        self.assertEqual(json.loads(shown.stdout)["card"], saved_card)
        shown_session = subprocess.run(command + ["show-session", session_id], capture_output=True, text=True)
        self.assertEqual(json.loads(shown_session.stdout)["session"]["id"], session_id)
        summary = subprocess.run(command + ["summary", "--session", session_id], capture_output=True, text=True)
        self.assertEqual(json.loads(summary.stdout)["counts"], {"added": 1, "updated": 0})
        self.assertEqual(storage.configured_library(type("Args", (), {"library": None, "config": config})()).root, chosen.resolve())


if __name__ == "__main__":
    unittest.main()
