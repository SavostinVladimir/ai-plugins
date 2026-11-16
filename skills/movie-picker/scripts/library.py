#!/usr/bin/env python3
"""Persist Movie Picker cards and session changes using only the standard library."""

from __future__ import annotations

import argparse
import copy
import json
import math
import os
from pathlib import Path
import re
import sys
import tempfile
import tomllib
import unicodedata
import uuid
from datetime import datetime, timezone


VERSION = 1
DEFAULT_CONFIG = Path(__file__).resolve().parents[1] / "config.toml"
ID_PATTERN = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9_-]{0,79}\Z")
STATUSES = {"unknown", "planned", "watching", "completed", "dropped"}
STATES = {"active", "selected", "ended_without_choice"}
TITLE_FIELDS = {
    "title", "original_title", "aliases", "year", "kind", "genres", "countries",
    "runtime_minutes", "series_info", "watch_status", "progress", "user_rating",
    "impression", "season_feedback", "sources",
}
SESSION_FIELDS = {
    "state", "request_summary", "current_constraints", "directions", "rounds",
    "unresolved_feedback", "process_notes",
}


def now():
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")


def identifier(value):
    if not isinstance(value, str) or not ID_PATTERN.fullmatch(value):
        raise ValueError("Invalid record ID; use letters, digits, underscores, or hyphens.")
    return value


def read_json(path):
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict) or value.get("schema_version") != VERSION:
        raise ValueError(f"Expected a schema_version {VERSION} object: {path}")
    return value


def read_input(path):
    value = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError("Input must be a JSON object.")
    return value


def atomic_text(path, body):
    """Replace one complete file; an interrupted write leaves the old file intact."""
    temp_path = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", dir=path.parent, prefix=f".{path.name}.",
            delete=False,
        ) as handle:
            temp_path = Path(handle.name)
            handle.write(body)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temp_path, path)
    finally:
        if temp_path is not None and temp_path.exists():
            temp_path.unlink()


def write_json(path, value):
    atomic_text(path, json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n")


def check_fields(value, allowed):
    unknown = set(value) - allowed - {"id", "schema_version", "updated_at", "started_at"}
    if unknown:
        raise ValueError(f"Unknown input fields: {', '.join(sorted(unknown))}")
    if "schema_version" in value and value["schema_version"] != VERSION:
        raise ValueError("Unsupported input schema version.")


def rating(value):
    if value is not None and (
        isinstance(value, bool) or not isinstance(value, (int, float))
        or not math.isfinite(value) or not 0 <= value <= 10
    ):
        raise ValueError("Personal ratings must be finite numbers from 0 to 10, or null.")


def text_list(value, field, nullable=False):
    if nullable and value is None:
        return
    if not isinstance(value, list) or any(not isinstance(x, str) or not x.strip() for x in value):
        raise ValueError(f"{field} must be a list of nonempty strings.")


def validate_title(card):
    if not isinstance(card.get("title"), str) or not card["title"].strip():
        raise ValueError("A nonempty title is required.")
    if not isinstance(card.get("kind"), str) or card["kind"] not in {"movie", "series"}:
        raise ValueError("kind must be movie or series.")
    year = card.get("year")
    if year is not None and (type(year) is not int or not 1 <= year <= 9999):
        raise ValueError("year must be a positive four-digit-range integer or null.")
    for field in ("original_title", "impression"):
        if card.get(field) is not None and not isinstance(card[field], str):
            raise ValueError(f"{field} must be text or null.")
    text_list(card.get("aliases", []), "aliases")
    for field in ("genres", "countries"):
        text_list(card.get(field), field, nullable=True)
    runtime = card.get("runtime_minutes")
    if runtime is not None and (
        isinstance(runtime, bool) or not isinstance(runtime, (int, float))
        or not math.isfinite(runtime) or runtime <= 0
    ):
        raise ValueError("runtime_minutes must be positive or null.")
    if not isinstance(card.get("watch_status"), str) or card["watch_status"] not in STATUSES:
        raise ValueError("Invalid watch_status.")
    if card.get("series_info") is not None and not isinstance(card["series_info"], dict):
        raise ValueError("series_info must be an object or null.")
    if card.get("progress") is not None and not isinstance(card["progress"], (str, dict)):
        raise ValueError("progress must be text, an object, or null.")
    rating(card.get("user_rating"))
    seasons = card.get("season_feedback", [])
    if not isinstance(seasons, list):
        raise ValueError("season_feedback must be a list.")
    seen = set()
    for season in seasons:
        if not isinstance(season, dict) or type(season.get("season")) is not int:
            raise ValueError("Each season feedback entry needs an integer season.")
        number = season["season"]
        if number < 0 or number in seen:
            raise ValueError("Season numbers must be nonnegative and unique.")
        seen.add(number)
        rating(season.get("user_rating"))
        if season.get("impression") is not None and not isinstance(season["impression"], str):
            raise ValueError("Season impressions must be text or null.")
    if card["kind"] == "movie" and (seasons or card.get("series_info") is not None):
        raise ValueError("Season information belongs to series, not movies.")
    if not isinstance(card.get("sources", []), list) or any(
        not isinstance(source, dict) for source in card.get("sources", [])
    ):
        raise ValueError("sources must be a list of objects.")


def normalized(value):
    return " ".join(unicodedata.normalize("NFKC", value).casefold().split())


def names(card):
    text_list(card.get("aliases", []), "aliases")
    return {normalized(x) for x in [card.get("title"), card.get("original_title")]
            + card.get("aliases", []) if isinstance(x, str) and x.strip()}


class Library:
    def __init__(self, path):
        self.root = Path(path).expanduser()
        if not self.root.is_absolute():
            raise ValueError("The library path must be absolute.")
        self.root = self.root.resolve()

    def record_path(self, group, record_id):
        return self.root / group / f"{identifier(record_id)}.json"

    def init(self):
        for directory in (self.root, self.root / "titles", self.root / "sessions"):
            directory.mkdir(parents=True, exist_ok=True)
        profile = self.root / "profile.json"
        if not profile.exists():
            write_json(profile, {
                "schema_version": VERSION, "updated_at": now(),
                "explicit_preferences": [], "hypotheses": [],
            })
        else:
            read_json(profile)
        index, warnings = self.rebuild_index()
        if warnings:
            raise OSError("; ".join(warnings))
        return {"library_path": str(self.root), "title_count": len(index["titles"])}

    def cards(self):
        if not (self.root / "titles").is_dir():
            raise ValueError("Library is not initialized; configure it or run init first.")
        cards = []
        for path in sorted((self.root / "titles").glob("*.json")):
            card = read_json(path)
            if card.get("id") != path.stem:
                raise ValueError(f"Card ID does not match filename: {path}")
            identifier(card["id"])
            validate_title(card)
            cards.append(card)
        return cards

    def rebuild_index(self):
        entries = []
        for card in self.cards():
            entry = {field: card.get(field) for field in (
                "id", "title", "original_title", "aliases", "year", "kind", "genres",
                "countries", "watch_status", "user_rating",
            )}
            entry["season_ratings"] = [
                {"season": s["season"], "user_rating": s.get("user_rating")}
                for s in card.get("season_feedback", [])
            ]
            entry["record_path"] = f"titles/{card['id']}.json"
            entries.append(entry)
        path = self.root / "index.json"
        try:
            old = read_json(path)
            if old.get("titles") == entries:
                return old, []
        except (OSError, ValueError):
            pass
        index = {"schema_version": VERSION, "updated_at": now(), "titles": entries}
        try:
            write_json(path, index)
            return index, []
        except OSError as error:
            return index, [f"Cards were read, but the derived index was not saved: {error}"]

    def context(self, recent=3):
        index, warnings = self.rebuild_index()
        sessions = [read_json(path) for path in (self.root / "sessions").glob("*.json")]
        sessions.sort(key=lambda session: session.get("updated_at", ""), reverse=True)
        summaries = [{
            **{key: session.get(key) for key in (
                "id", "state", "request_summary", "current_constraints", "updated_at",
            )},
            "round_count": len(session.get("rounds", [])),
            "changed_title_count": len(session.get("catalog_changes", [])),
        } for session in sessions[:recent]]
        return {"library_path": str(self.root), "index": index,
                "profile": read_json(self.root / "profile.json"),
                "recent_sessions": summaries, "warnings": warnings}

    def save_session(self, patch):
        check_fields(patch, SESSION_FIELDS)
        record_id = identifier(patch["id"]) if "id" in patch else uuid.uuid4().hex
        path = self.record_path("sessions", record_id)
        if "id" in patch and not path.exists():
            raise ValueError("Session does not exist; omit id to start a new session.")
        stamp = now()
        session = read_json(path) if path.exists() else {
            "schema_version": VERSION, "id": record_id, "started_at": stamp,
            "state": "active", "request_summary": "", "current_constraints": {},
            "directions": [], "rounds": [], "feedback_refs": [], "catalog_changes": [],
            "unresolved_feedback": [], "process_notes": [],
        }
        for field in SESSION_FIELDS & patch.keys():
            session[field] = copy.deepcopy(patch[field])
        if not isinstance(session["state"], str) or session["state"] not in STATES:
            raise ValueError("Invalid session state.")
        if not isinstance(session["request_summary"], str):
            raise ValueError("request_summary must be text.")
        if not isinstance(session["current_constraints"], dict):
            raise ValueError("current_constraints must be an object.")
        for field in ("directions", "rounds", "unresolved_feedback", "process_notes"):
            if not isinstance(session[field], list):
                raise ValueError(f"{field} must be a list.")
        session["updated_at"] = stamp
        write_json(path, session)
        return {"session": session}

    def save_profile(self, patch):
        check_fields(patch, {"explicit_preferences", "hypotheses"})
        profile = read_json(self.root / "profile.json")
        for field in ("explicit_preferences", "hypotheses"):
            if field not in patch:
                continue
            values = patch[field]
            if not isinstance(values, list):
                raise ValueError(f"{field} must be a list.")
            seen = set()
            for item in values:
                if not isinstance(item, dict) or not isinstance(item.get("statement"), str):
                    raise ValueError("Profile entries need an id and statement.")
                entry_id = identifier(item.get("id"))
                if entry_id in seen or not item["statement"].strip():
                    raise ValueError("Profile entries need unique IDs and nonempty statements.")
                seen.add(entry_id)
                if field == "hypotheses" and item.get("confidence") not in {"low", "medium", "high"}:
                    raise ValueError("Hypothesis confidence must be low, medium, or high.")
            profile[field] = copy.deepcopy(values)
        profile["updated_at"] = now()
        write_json(self.root / "profile.json", profile)
        return {"profile": profile}

    def save_title(self, patch, session_id):
        check_fields(patch, TITLE_FIELDS)
        session_path = self.record_path("sessions", session_id)
        session = read_json(session_path)
        cards = self.cards()
        existing = None
        if "id" in patch:
            path = self.record_path("titles", patch["id"])
            if not path.exists():
                raise ValueError("Title does not exist; omit id to create a new card.")
            existing = read_json(path)
        else:
            matches = [card for card in cards if names(card) & names(patch)
                       and card["kind"] == patch.get("kind")
                       and (patch.get("year") is None or card.get("year") is None
                            or card["year"] == patch["year"])]
            if len(matches) > 1:
                raise ValueError("Ambiguous title match; identify the work and reuse its id.")
            existing = matches[0] if matches else None
        record_id = existing["id"] if existing else uuid.uuid4().hex
        card = copy.deepcopy(existing) if existing else {
            "schema_version": VERSION, "id": record_id, "title": "", "original_title": None,
            "aliases": [], "year": None, "kind": None, "genres": None, "countries": None,
            "runtime_minutes": None, "series_info": None, "watch_status": "unknown",
            "progress": None, "user_rating": None, "impression": None,
            "season_feedback": [], "sources": [],
        }
        for field in TITLE_FIELDS & patch.keys():
            if field != "season_feedback":
                card[field] = copy.deepcopy(patch[field])
        if "season_feedback" in patch:
            seasons = patch["season_feedback"]
            if not isinstance(seasons, list) or any(
                not isinstance(s, dict) or type(s.get("season")) is not int for s in seasons
            ):
                raise ValueError("season_feedback entries need an integer season.")
            if len({s["season"] for s in seasons}) != len(seasons):
                raise ValueError("Duplicate seasons in one patch.")
            merged = {s["season"]: copy.deepcopy(s) for s in card["season_feedback"]}
            for season in seasons:
                previous = merged.get(season["season"], {"season": season["season"], "user_rating": None})
                merged[season["season"]] = {**previous, **season}
            card["season_feedback"] = [merged[number] for number in sorted(merged)]
        validate_title(card)
        if existing:
            for old_name in (existing.get("title"), existing.get("original_title")):
                if isinstance(old_name, str) and old_name.strip() and normalized(old_name) not in names(card):
                    card["aliases"].append(old_name)
        if any(other["id"] != record_id and names(other) & names(card)
               and other["kind"] == card["kind"] and other.get("year") == card.get("year")
               for other in cards):
            raise ValueError("This identity matches another card; resolve the duplicate first.")
        fields = sorted(field for field in TITLE_FIELDS if not existing or card.get(field) != existing.get(field))
        if not fields:
            return {"card": card, "card_saved": True, "change_kind": "unchanged",
                    "index_saved": None, "session_recorded": None, "warnings": []}
        card["updated_at"] = now()
        write_json(self.record_path("titles", record_id), card)
        change_kind = "updated" if existing else "added"
        warnings = []
        index_saved = False
        try:
            _, index_warnings = self.rebuild_index()
            warnings.extend(index_warnings)
            index_saved = not index_warnings
        except (OSError, ValueError) as error:
            warnings.append(f"Card saved, but the index could not be rebuilt: {error}")
        changes = session.setdefault("catalog_changes", [])
        event = next((event for event in changes if event["title_id"] == record_id), None)
        if event is None:
            changes.append({"title_id": record_id, "change_kind": change_kind, "fields": fields})
        else:
            event["fields"] = sorted(set(event.get("fields", [])) | set(fields))
        refs = session.setdefault("feedback_refs", [])
        if not any(ref.get("title_id") == record_id for ref in refs):
            refs.append({"title_id": record_id})
        session["updated_at"] = now()
        session_recorded = True
        try:
            write_json(session_path, session)
        except OSError as error:
            session_recorded = False
            warnings.append(f"Card saved, but session accounting was not saved: {error}")
        return {"card": card, "card_saved": True, "change_kind": change_kind,
                "index_saved": index_saved, "session_recorded": session_recorded,
                "warnings": warnings}

    def summary(self, session_id):
        session = read_json(self.record_path("sessions", session_id))
        groups = {"added": [], "updated": []}
        warnings = []
        for event in session.get("catalog_changes", []):
            try:
                card = read_json(self.record_path("titles", event["title_id"]))
                item = {field: card.get(field) for field in (
                    "id", "title", "year", "kind", "user_rating", "season_feedback", "impression",
                )}
                item["fields"] = event.get("fields", [])
                groups[event["change_kind"]].append(item)
            except (OSError, ValueError, KeyError) as error:
                warnings.append(f"A recorded change could not be summarized: {error}")
        return {"session_id": session_id, **groups,
                "counts": {key: len(value) for key, value in groups.items()},
                "complete": not warnings, "warnings": warnings}


def configured_library(args):
    path = args.library
    if not path:
        with args.config.open("rb") as handle:
            path = tomllib.load(handle).get("library_path")
    if not isinstance(path, str) or not path.strip():
        raise ValueError("No library path is configured. Ask the user to choose one, then configure it.")
    return Library(path)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--library", help="Use this absolute library path for the current call.")
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    commands = parser.add_subparsers(dest="command", required=True)
    configure = commands.add_parser("configure", help="Initialize a user-chosen library and set its path.")
    configure.add_argument("path")
    commands.add_parser("init", help="Initialize missing files at the selected library path.")
    context = commands.add_parser("context", help="Read index, profile, and recent session summaries.")
    context.add_argument("--recent", type=int, default=3, choices=range(0, 26), metavar="0..25")
    commands.add_parser("rebuild-index")
    for command in ("show-title", "show-session"):
        commands.add_parser(command).add_argument("id")
    for command in ("save-title", "save-session", "save-profile"):
        sub = commands.add_parser(command)
        sub.add_argument("--input", type=Path, required=True)
        if command == "save-title":
            sub.add_argument("--session", required=True)
    commands.add_parser("summary").add_argument("--session", required=True)
    args = parser.parse_args(argv)
    try:
        if args.command == "configure":
            library = Library(args.path)
            result = library.init()
            atomic_text(args.config, "# Skill-local configuration.\n"
                        + "library_path = " + json.dumps(str(library.root), ensure_ascii=True) + "\n")
            result["config_path"] = str(args.config)
        else:
            library = configured_library(args)
            if args.command == "init":
                result = library.init()
            elif args.command == "context":
                result = library.context(args.recent)
            elif args.command == "rebuild-index":
                index, warnings = library.rebuild_index()
                result = {"index": index, "warnings": warnings}
            elif args.command in {"show-title", "show-session"}:
                group = "titles" if args.command == "show-title" else "sessions"
                key = "card" if group == "titles" else "session"
                result = {key: read_json(library.record_path(group, args.id))}
            elif args.command == "summary":
                result = library.summary(args.session)
            else:
                patch = read_input(args.input)
                if args.command == "save-title":
                    result = library.save_title(patch, args.session)
                elif args.command == "save-session":
                    result = library.save_session(patch)
                else:
                    result = library.save_profile(patch)
        print(json.dumps({"ok": True, **result}, ensure_ascii=False, allow_nan=False))
        return 0
    except (OSError, ValueError) as error:
        print(json.dumps({"ok": False, "error": str(error)}, ensure_ascii=False))
        return 1


if __name__ == "__main__":
    sys.exit(main())
