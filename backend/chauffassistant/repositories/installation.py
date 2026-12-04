"""Households, room assignments and bounded daily telemetry history."""

import copy
import json
import os
from datetime import timedelta
from pathlib import Path

from chauffassistant.models.errors import require
from chauffassistant.models.protocol import instant, now, stamp
from chauffassistant.repositories.storage import read_json, write_json


class Installation:
    def __init__(self, directory):
        self.directory = Path(directory)
        self.path = self.directory / "installation.json"
        self.layout = read_json(self.path, {"houses": [], "rooms": [], "assignments": []})
        self.validate(self.layout)

    @staticmethod
    def validate(layout):
        require(
            isinstance(layout, dict) and not layout.keys() - {"houses", "rooms", "assignments"},
            "Organisation invalide",
        )
        houses, rooms, assigned = {}, {}, set()
        for key, limit in [("houses", 100), ("rooms", 1000), ("assignments", 5000)]:
            require(
                isinstance(layout.get(key), list) and len(layout[key]) <= limit,
                "Installation trop volumineuse",
            )
        for kind, values in [("houses", houses), ("rooms", rooms)]:
            for item in layout[kind]:
                require(
                    isinstance(item, dict)
                    and isinstance(item.get("id"), str)
                    and 0 < len(item["id"]) <= 100
                    and isinstance(item.get("name"), str)
                    and 0 < len(item["name"].strip()) <= 160
                    and item["id"] not in values,
                    "Maison ou pièce invalide ou dupliquée",
                )
                require(not item.keys() - ({"id", "name", "house_id"} if kind == "rooms" else {"id", "name"}))
                if kind == "rooms":
                    require(item.get("house_id") in houses, "Maison inconnue")
                values[item["id"]] = item
        for item in layout["assignments"]:
            require(isinstance(item, dict) and not item.keys() - {"id", "kind", "room_id"})
            key = (item.get("kind"), item.get("id"))
            require(
                isinstance(item.get("id"), str)
                and 0 < len(item["id"]) <= 200
                and item.get("kind") in {"miner", "sensor"}
                and item.get("room_id") in rooms
                and key not in assigned,
                "Affectation invalide ou dupliquée",
            )
            assigned.add(key)

    def save(self, layout):
        self.validate(layout)
        write_json(self.path, layout)
        self.layout = copy.deepcopy(layout)
        return self.layout

    def append(self, records):
        self.directory.mkdir(parents=True, exist_ok=True, mode=0o700)
        path = self.directory / ("history-" + now().strftime("%Y-%m-%d") + ".jsonl")
        fd = os.open(path, os.O_CREAT | os.O_APPEND | os.O_WRONLY, 0o600)
        with os.fdopen(fd, "a") as stream:
            for source in records:
                record = {**source, "time": source.get("time") or stamp()}
                assignment = next(
                    (
                        a
                        for a in self.layout["assignments"]
                        if a["id"] == record["id"] and a["kind"] == record["kind"]
                    ),
                    None,
                )
                if assignment:
                    record["room_id"] = assignment["room_id"]
                    room = next(r for r in self.layout["rooms"] if r["id"] == assignment["room_id"])
                    record["house_id"] = room["house_id"]
                stream.write(json.dumps(record, ensure_ascii=False, allow_nan=False) + "\n")
        cutoff = (now() - timedelta(days=30)).strftime("%Y-%m-%d")
        for old in self.directory.glob("history-*.jsonl"):
            if old.name[8:18] < cutoff:
                old.unlink()

    def history(self, since, filters):
        result = []
        for path in sorted(self.directory.glob("history-*.jsonl"), reverse=True):
            if path.name[8:18] < since.strftime("%Y-%m-%d"):
                continue
            records = [json.loads(line) for line in path.read_text().splitlines() if line]
            for record in reversed(records):
                if instant(record["time"]) >= since and all(
                    not value or record.get(key) == value for key, value in filters.items()
                ):
                    result.append(record)
                    if len(result) == 5000:
                        return result
        return result
