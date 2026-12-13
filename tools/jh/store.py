"""Access to the write model in ``data/`` (SPEC §1, §2).

Companies are keyed by file stem. Events are append-only JSONL, one file per
month. Loading is deterministic: companies sorted by id, events sorted by
(ts, file, line) so the read model and views are reproducible.
"""

import json

from . import yamlio
from .cards import parse_card
from .morning import load_morning_file
from .errors import JhError, ValidationError
from .schema import (
    normalize_company,
    normalize_tasks,
    validate_company,
    validate_event,
    validate_tasks,
)
from .util import parse_dt


class Store:
    def __init__(self, repo):
        self.repo = repo

    # -- companies ---------------------------------------------------------
    def company_ids(self):
        d = self.repo.companies_dir
        if not d.exists():
            return []
        return sorted(p.stem for p in d.glob("*.yaml"))

    def load_company(self, cid):
        path = self.repo.company_file(cid)
        data = yamlio.load(path)
        if data is None:
            raise JhError(f"company not found: {cid}")
        return data

    def load_companies(self):
        return [self.load_company(cid) for cid in self.company_ids()]

    def save_company(self, data, expected_id=None):
        errs = validate_company(data, expected_id=expected_id or data.get("id"))
        if errs:
            raise ValidationError(errs)
        yamlio.write(self.repo.company_file(data["id"]), normalize_company(data))

    def company_exists(self, cid):
        return self.repo.company_file(cid).exists()

    # -- tasks -------------------------------------------------------------
    def load_tasks(self):
        data = yamlio.load(self.repo.tasks_file)
        if data is None:
            return []
        if not isinstance(data, list):
            raise ValidationError("tasks.yaml: must be a list")
        return data

    def save_tasks(self, tasks):
        errs = validate_tasks(tasks)
        if errs:
            raise ValidationError(errs)
        yamlio.write(self.repo.tasks_file, normalize_tasks(tasks))

    # -- events ------------------------------------------------------------
    def append_event(self, ev):
        errs = validate_event(ev)
        if errs:
            raise ValidationError(errs)
        dt, _ = parse_dt(ev["ts"])
        month = dt.strftime("%Y-%m")
        path = self.repo.events_file(month)
        path.parent.mkdir(parents=True, exist_ok=True)
        line = json.dumps(ev, ensure_ascii=False, separators=(",", ":"))
        with path.open("a", encoding="utf-8") as f:
            f.write(line + "\n")

    def load_events(self):
        """All events sorted by (ts, filename, line index)."""
        d = self.repo.events_dir
        if not d.exists():
            return []
        rows = []
        for path in sorted(d.glob("*.jsonl")):
            with path.open("r", encoding="utf-8") as f:
                for idx, raw in enumerate(f):
                    raw = raw.strip()
                    if not raw:
                        continue
                    try:
                        ev = json.loads(raw)
                    except json.JSONDecodeError as exc:
                        raise JhError(f"malformed event in {path.name}:{idx + 1}: {exc}")
                    rows.append((ev.get("ts", ""), path.name, idx, ev))
        rows.sort(key=lambda r: (r[0], r[1], r[2]))
        return [r[3] for r in rows]

    def latest_event_ts(self):
        events = self.load_events()
        if not events:
            return None
        return events[-1].get("ts")

    # -- morning / cards ---------------------------------------------------
    def load_morning(self):
        """朝の報告を日付順に。``(rows, bad)``。rows は ``[(日付, 辞書)]``、bad は読めなかったファイル名。

        壊れたファイルは読み飛ばす（例外を build に伝えると、jh の書き込みコマンドが全部止まる）。
        """
        d = self.repo.morning_dir
        rows, bad = [], []
        if d.exists():
            for path in sorted(d.glob("????-??-??.json")):
                try:
                    rows.append((path.stem, load_morning_file(path)))
                except ValueError:
                    bad.append(path.name)
        return rows, bad

    def load_cards(self):
        """承認のカードをファイル名順に。``(cards, bad)``。壊れたものは bad に回す。"""
        d = self.repo.cards_dir
        cards, bad = [], []
        if d.exists():
            for path in sorted(d.glob("*.md")):
                try:
                    cards.append(parse_card(path))
                except (ValueError, OSError):
                    bad.append(path.name)
        return cards, bad

    # -- config ------------------------------------------------------------
    def load_config(self):
        data = yamlio.load(self.repo.config_file)
        return data if isinstance(data, dict) else {}
