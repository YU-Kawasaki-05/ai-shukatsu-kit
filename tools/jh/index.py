"""Read-model SQLite index (SPEC §0 CQRS, §1).

``build/index.sqlite`` is disposable and gitignored. Rebuilt from ``data/`` on
every ``jh build``. Tables: companies, deadlines, tasks, events, documents.
Rows are inserted in a deterministic order so the index is reproducible.
"""

import json
import sqlite3

_SCHEMA = """
CREATE TABLE companies (
    id TEXT PRIMARY KEY,
    name TEXT,
    cluster INTEGER,
    tier TEXT,
    layer REAL,
    lane TEXT,
    stage TEXT,
    next_action TEXT,
    win_path TEXT,
    concerns TEXT,
    note TEXT,
    w INTEGER, f INTEGER, m INTEGER, e INTEGER, r INTEGER,
    flags TEXT,
    links_research TEXT,
    ds_state TEXT,
    ds_checked TEXT,
    ds_source TEXT,
    ds_next_check TEXT,
    ds_reason TEXT,
    ds_decided_by TEXT,
    portal TEXT,
    watch_urls TEXT,
    updated TEXT
);
CREATE TABLE deadlines (
    company TEXT,
    seq INTEGER,
    date TEXT,
    label TEXT,
    kind TEXT,
    done INTEGER
);
CREATE TABLE tasks (
    id TEXT PRIMARY KEY,
    title TEXT,
    company TEXT,
    kind TEXT,
    applyDecision INTEGER,
    priority TEXT,
    due TEXT,
    dueLabel TEXT,
    summary TEXT,
    effort TEXT,
    link TEXT,
    locked INTEGER
);
CREATE TABLE events (
    seq INTEGER PRIMARY KEY,
    ts TEXT,
    company TEXT,
    type TEXT,
    payload TEXT,
    note TEXT,
    by TEXT
);
CREATE TABLE documents (
    company TEXT,
    seq INTEGER,
    type TEXT,
    question TEXT,
    file TEXT,
    story TEXT,
    chars INTEGER,
    submitted TEXT,
    result TEXT
);
"""


def build_index(repo, companies, tasks, events):
    path = repo.index_db
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        path.unlink()
    conn = sqlite3.connect(str(path))
    try:
        conn.executescript(_SCHEMA)
        _insert_companies(conn, companies)
        _insert_tasks(conn, tasks)
        _insert_events(conn, events)
        conn.commit()
    finally:
        conn.close()


def _insert_companies(conn, companies):
    for c in sorted(companies, key=lambda x: x.get("id", "")):
        axes = c.get("axes") or {}
        links = c.get("links") or {}
        ds = c.get("deadline_status") or {}
        conn.execute(
            "INSERT INTO companies VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (
                c.get("id"),
                c.get("name"),
                c.get("cluster"),
                c.get("tier"),
                c.get("layer"),
                c.get("lane"),
                c.get("stage"),
                c.get("next_action"),
                c.get("win_path"),
                c.get("concerns"),
                c.get("note"),
                axes.get("w"),
                axes.get("f"),
                axes.get("m"),
                axes.get("e"),
                axes.get("r"),
                json.dumps(c.get("flags") or [], ensure_ascii=False),
                links.get("research"),
                ds.get("state"),
                ds.get("checked"),
                ds.get("source"),
                ds.get("next_check"),
                ds.get("reason"),
                ds.get("decided_by"),
                c.get("portal"),
                json.dumps(c.get("watch_urls") or [], ensure_ascii=False),
                c.get("updated"),
            ),
        )
        for seq, d in enumerate(c.get("deadlines") or []):
            conn.execute(
                "INSERT INTO deadlines VALUES (?,?,?,?,?,?)",
                (c.get("id"), seq, d.get("date"), d.get("label"), d.get("kind"),
                 1 if d.get("done") else 0),
            )
        for seq, doc in enumerate(c.get("documents") or []):
            conn.execute(
                "INSERT INTO documents VALUES (?,?,?,?,?,?,?,?,?)",
                (
                    c.get("id"),
                    seq,
                    doc.get("type"),
                    doc.get("question"),
                    doc.get("file"),
                    json.dumps(doc.get("story") or [], ensure_ascii=False),
                    doc.get("chars"),
                    doc.get("submitted"),
                    doc.get("result"),
                ),
            )


def _insert_tasks(conn, tasks):
    for t in sorted(tasks, key=lambda x: x.get("id", "")):
        conn.execute(
            "INSERT INTO tasks VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
            (
                t.get("id"),
                t.get("title"),
                t.get("company"),
                t.get("kind"),
                1 if t.get("applyDecision") else 0,
                t.get("priority"),
                t.get("due"),
                t.get("dueLabel"),
                t.get("summary"),
                t.get("effort"),
                t.get("link"),
                1 if t.get("locked") else 0,
            ),
        )


def _insert_events(conn, events):
    for seq, ev in enumerate(events):
        conn.execute(
            "INSERT INTO events VALUES (?,?,?,?,?,?,?)",
            (
                seq,
                ev.get("ts"),
                ev.get("company"),
                ev.get("type"),
                json.dumps(ev.get("payload") or {}, ensure_ascii=False),
                ev.get("note"),
                ev.get("by"),
            ),
        )
