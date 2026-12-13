"""Schema definitions and validation (SPEC §2, audit rule R1).

Validators return a list of human-readable error strings (empty == valid) so
callers can aggregate. ``normalize_company`` / ``normalize_task`` produce the
canonical, field-ordered structures written by :mod:`tools.jh.yamlio`.
"""

from .util import parse_dt
from .yamlio import FlowMap

TIERS = ["◎", "○", "🎫", "🛡", "✕"]
LANES = ["active", "now", "autumn", "winter", "waiting", "done"]
LAYERS = [1, 1.5, 2, 3, 4]
DEADLINE_KINDS = ["es", "test", "interview", "event", "decision", "other"]
# deadline_status.state (SPEC §2.1).
DEADLINE_STATES = ["confirmed", "unpublished", "access_required", "closed", "not_target"]
# States that mean "AIが確認できていない/未確定" and therefore require both a
# last-checked date and a next-check date.
_RECHECK_STATES = {"unpublished", "access_required", "closed"}
# portal (SPEC §2.1):
# 企業応募者ページ/アカウントの登録状態。多くの企業は募集を登録者にのみ告知するため、
# 未登録は「公開ページにもメールにも出ない」構造的な取りこぼしを生む。
#   registered      = 登録済み
#   not_registered  = 未登録（登録が必要だがまだしていない）
#   not_applicable  = 企業応募者ページ不要（外部の採用管理サービスで完結）
#   unknown         = 未確認（既定値）
PORTAL_STATES = ["registered", "not_registered", "not_applicable", "unknown"]
DECIDED_BY = ["本人", "AI"]
EVENT_TYPES = [
    "note",
    "contact",  # 会社側からの実際の連絡（メール受信・応募者ページ新着等）専用。
               # noteとの違い: noteはAI/本人の内部記録・調査も含むため
               # bin/deadline-alertの「動きが止まっている」検知が事後追記のnoteに
               # 惑わされる問題があった。相手からの連絡はcontactで記録し分ける。
    "stage_change",
    "deadline_set",
    "deadline_done",
    "deadline_undone",  # done の取り違えを戻した記録
    "deadline_status_set",
    "deadline_edit",
    "deadline_removed",
    "es_submitted",
    "result",
    "task",
    "research_update",
    "legacy",
]
TASK_KINDS = ["question", "active", "done"]
PRIORITIES = ["high", "normal"]
# task.owner: 「あなたの番」（you）か「AI の番」（ai）か。kind: active のとき today.html が見る。
TASK_OWNERS = ["you", "ai"]
AXES_KEYS = ["w", "f", "m", "e", "r"]

# Canonical field order for data/companies/<id>.yaml (SPEC §2.1).
COMPANY_FIELD_ORDER = [
    "id",
    "name",
    "cluster",
    "tier",
    "layer",
    "axes",
    "lane",
    "stage",
    "next_action",
    "deadlines",
    "deadline_status",
    "portal",
    "watch_urls",
    "win_path",
    "concerns",
    "flags",
    "note",
    "links",
    "documents",
    "updated",
]
DEADLINE_FIELD_ORDER = ["date", "label", "kind"]
DEADLINE_STATUS_FIELD_ORDER = ["state", "checked", "source", "next_check", "reason", "decided_by"]
DOCUMENT_FIELD_ORDER = [
    "type",
    "question",
    "file",
    "story",
    "chars",
    "submitted",
    "result",
]
TASK_FIELD_ORDER = [
    "id",
    "title",
    "company",
    "kind",
    "owner",
    "applyDecision",
    "priority",
    "due",
    "dueLabel",
    "summary",
    "effort",
    "link",
    "locked",
]
EVENT_FIELD_ORDER = ["ts", "company", "type", "payload", "note", "by"]

# id must not contain path/mapping separators (SPEC §2.1).
_FORBIDDEN_ID_CHARS = set("/:")


def _is_int(v):
    return isinstance(v, int) and not isinstance(v, bool)


def _valid_date(v):
    try:
        parse_dt(v)
        return True
    except (ValueError, TypeError):
        return False


# --------------------------------------------------------------------------
# company
# --------------------------------------------------------------------------
def validate_company(data, expected_id=None):
    e = []
    if not isinstance(data, dict):
        return ["company: not a mapping"]

    cid = data.get("id")
    if not isinstance(cid, str) or not cid.strip():
        e.append("id: required non-empty string")
    else:
        bad = _FORBIDDEN_ID_CHARS & set(cid)
        if bad:
            e.append(f"id: must not contain {sorted(bad)}")
        if expected_id is not None and cid != expected_id:
            e.append(f"id: {cid!r} must match filename {expected_id!r}")

    if not isinstance(data.get("name"), str) or not data.get("name", "").strip():
        e.append("name: required non-empty string")

    cluster = data.get("cluster")
    if not _is_int(cluster) or not (1 <= cluster <= 10):
        e.append("cluster: required int 1..10")

    tier = data.get("tier")
    if tier not in TIERS:
        e.append(f"tier: required one of {TIERS}")

    if "layer" in data and data["layer"] is not None and data["layer"] not in LAYERS:
        e.append(f"layer: must be one of {LAYERS}")

    axes = data.get("axes")
    if not isinstance(axes, dict):
        e.append("axes: required mapping {w,f,m,e,r}")
    else:
        if set(axes.keys()) != set(AXES_KEYS):
            e.append(f"axes: keys must be exactly {AXES_KEYS}")
        for k in AXES_KEYS:
            v = axes.get(k)
            if not _is_int(v) or not (1 <= v <= 5):
                e.append(f"axes.{k}: required int 1..5")

    lane = data.get("lane")
    if lane not in LANES:
        e.append(f"lane: required one of {LANES}")

    for opt in ("stage", "next_action", "concerns", "note"):
        if opt in data and data[opt] is not None and not isinstance(data[opt], str):
            e.append(f"{opt}: must be a string")

    deadlines = data.get("deadlines")
    if deadlines is not None:
        if not isinstance(deadlines, list):
            e.append("deadlines: must be a list")
        else:
            for i, d in enumerate(deadlines):
                if not isinstance(d, dict):
                    e.append(f"deadlines[{i}]: must be a mapping")
                    continue
                if not _valid_date(d.get("date")):
                    e.append(f"deadlines[{i}].date: invalid or missing date")
                if not isinstance(d.get("label"), str) or not d.get("label"):
                    e.append(f"deadlines[{i}].label: required string")
                if "kind" in d and d["kind"] not in DEADLINE_KINDS:
                    e.append(f"deadlines[{i}].kind: must be one of {DEADLINE_KINDS}")
                if "done" in d and not isinstance(d["done"], bool):
                    e.append(f"deadlines[{i}].done: must be a bool")

    e.extend(_validate_deadline_status(data.get("deadline_status")))

    win_path = data.get("win_path")
    if tier == "◎":
        if not isinstance(win_path, str) or not win_path.strip():
            e.append("win_path: required non-empty for tier ◎ (R4)")
    elif win_path is not None and not isinstance(win_path, str):
        e.append("win_path: must be a string")

    portal = data.get("portal")
    if portal is not None and portal not in PORTAL_STATES:
        e.append(f"portal: required one of {PORTAL_STATES}")

    watch_urls = data.get("watch_urls")
    if watch_urls is not None:
        if not isinstance(watch_urls, list) or not all(isinstance(x, str) for x in watch_urls):
            e.append("watch_urls: must be a list of strings")
        else:
            for u in watch_urls:
                # 相対・スキームなしは拒否。巡回先として解決できない URL を
                # 入れると「確認したが窓はなかった」という誤った記録が残る。
                if not (u.startswith("https://") or u.startswith("http://")):
                    e.append(f"watch_urls: must start with https:// or http:// — got {u!r}")

    flags = data.get("flags")
    if flags is not None:
        if not isinstance(flags, list) or not all(isinstance(x, str) for x in flags):
            e.append("flags: must be a list of strings")

    links = data.get("links")
    if links is not None:
        if not isinstance(links, dict):
            e.append("links: must be a mapping")
        elif "research" in links and not isinstance(links["research"], str):
            e.append("links.research: must be a string path")

    documents = data.get("documents")
    if documents is not None:
        if not isinstance(documents, list):
            e.append("documents: must be a list")
        else:
            for i, doc in enumerate(documents):
                e.extend(_validate_document(doc, i))

    if "updated" in data and data["updated"] is not None and not _valid_date(data["updated"]):
        e.append("updated: invalid date")

    return e


def _validate_document(doc, i):
    e = []
    if not isinstance(doc, dict):
        return [f"documents[{i}]: must be a mapping"]
    for key in ("type", "question", "file", "result"):
        if key in doc and doc[key] is not None and not isinstance(doc[key], str):
            e.append(f"documents[{i}].{key}: must be a string")
    if "story" in doc and doc["story"] is not None:
        if not isinstance(doc["story"], list) or not all(
            isinstance(x, str) for x in doc["story"]
        ):
            e.append(f"documents[{i}].story: must be a list of strings")
    if "chars" in doc and doc["chars"] is not None and not _is_int(doc["chars"]):
        e.append(f"documents[{i}].chars: must be an int")
    if "submitted" in doc and doc["submitted"] is not None and not _valid_date(doc["submitted"]):
        e.append(f"documents[{i}].submitted: invalid date")
    return e


def _validate_deadline_status(ds):
    """deadline_status サブスキーマ (SPEC §2.1 追加).

    state 必須enum／unpublished・access_required・closed は checked と next_check
    必須／not_target は reason と decided_by 必須。
    """
    if ds is None:
        return []
    if not isinstance(ds, dict):
        return ["deadline_status: must be a mapping"]
    e = []
    state = ds.get("state")
    if state not in DEADLINE_STATES:
        e.append(f"deadline_status.state: required one of {DEADLINE_STATES}")
    for k in ("checked", "source", "next_check", "reason", "decided_by"):
        if k in ds and ds[k] is not None and not isinstance(ds[k], str):
            e.append(f"deadline_status.{k}: must be a string")
    for k in ("checked", "next_check"):
        if ds.get(k) is not None and isinstance(ds.get(k), str) and not _valid_date(ds[k]):
            e.append(f"deadline_status.{k}: invalid date")
    if state in _RECHECK_STATES:
        if not (isinstance(ds.get("checked"), str) and ds["checked"].strip()):
            e.append(f"deadline_status.checked: required for state {state}")
        if not (isinstance(ds.get("next_check"), str) and ds["next_check"].strip()):
            e.append(f"deadline_status.next_check: required for state {state}")
    if state == "not_target":
        if not (isinstance(ds.get("reason"), str) and ds["reason"].strip()):
            e.append("deadline_status.reason: required for not_target")
        decided = ds.get("decided_by")
        if not (isinstance(decided, str) and decided.strip()):
            e.append("deadline_status.decided_by: required for not_target")
        elif decided not in DECIDED_BY:
            e.append(f"deadline_status.decided_by: must be one of {DECIDED_BY}")
    return e


def normalize_company(data):
    """Return a field-ordered dict ready for deterministic YAML serialization.

    Only keys present (non-None) are emitted, in canonical order. Compact
    sub-maps (axes / deadline / document items) are wrapped for flow style.
    """
    out = {}
    for key in COMPANY_FIELD_ORDER:
        if key not in data or data[key] is None:
            continue
        val = data[key]
        if key == "axes":
            out["axes"] = FlowMap((k, val[k]) for k in AXES_KEYS)
        elif key == "deadlines":
            out["deadlines"] = [_order_flow(d, DEADLINE_FIELD_ORDER) for d in val]
        elif key == "documents":
            out["documents"] = [_order_flow(d, DOCUMENT_FIELD_ORDER) for d in val]
        elif key == "deadline_status":
            out["deadline_status"] = _order_block(val, DEADLINE_STATUS_FIELD_ORDER)
        else:
            out[key] = val
    return out


def _order_block(d, order):
    """Ordered plain dict (block style) for a nested mapping like deadline_status."""
    out = {}
    for k in order:
        if k in d and d[k] is not None:
            out[k] = d[k]
    for k in sorted(d):
        if k not in out and d[k] is not None:
            out[k] = d[k]
    return out


def _order_flow(d, order):
    fm = FlowMap()
    for k in order:
        if k in d and d[k] is not None:
            fm[k] = d[k]
    # preserve any unexpected extra keys deterministically (sorted)
    for k in sorted(d):
        if k not in fm and d[k] is not None:
            fm[k] = d[k]
    return fm


# --------------------------------------------------------------------------
# tasks
# --------------------------------------------------------------------------
def validate_task(t, index=None):
    e = []
    where = f"tasks[{index}]" if index is not None else "task"
    if not isinstance(t, dict):
        return [f"{where}: must be a mapping"]
    if not isinstance(t.get("id"), str) or not t.get("id", "").strip():
        e.append(f"{where}.id: required non-empty string")
    if not isinstance(t.get("title"), str) or not t.get("title", "").strip():
        e.append(f"{where}.title: required non-empty string")
    if t.get("kind") not in TASK_KINDS:
        e.append(f"{where}.kind: required one of {TASK_KINDS}")
    if "owner" in t and t["owner"] is not None and t["owner"] not in TASK_OWNERS:
        e.append(f"{where}.owner: must be one of {TASK_OWNERS}")
    if "priority" in t and t["priority"] is not None and t["priority"] not in PRIORITIES:
        e.append(f"{where}.priority: must be one of {PRIORITIES}")
    if "company" in t and t["company"] is not None and not isinstance(t["company"], str):
        e.append(f"{where}.company: must be a string")
    if t.get("due") is not None and not _valid_date(t["due"]):
        e.append(f"{where}.due: invalid date")
    for boolkey in ("applyDecision", "locked"):
        if boolkey in t and t[boolkey] is not None and not isinstance(t[boolkey], bool):
            e.append(f"{where}.{boolkey}: must be a boolean")
    for strkey in ("dueLabel", "summary", "effort", "link"):
        if strkey in t and t[strkey] is not None and not isinstance(t[strkey], str):
            e.append(f"{where}.{strkey}: must be a string")
    return e


def validate_tasks(tasks):
    e = []
    if tasks is None:
        return e
    if not isinstance(tasks, list):
        return ["tasks.yaml: must be a list"]
    seen = {}
    for i, t in enumerate(tasks):
        e.extend(validate_task(t, i))
        if isinstance(t, dict) and isinstance(t.get("id"), str):
            if t["id"] in seen:
                e.append(f"tasks: duplicate id {t['id']!r} (R8)")
            seen[t["id"]] = i
    return e


def normalize_task(t):
    out = {}
    for key in TASK_FIELD_ORDER:
        if key in t and t[key] is not None:
            out[key] = t[key]
    return out


def normalize_tasks(tasks):
    return [normalize_task(t) for t in tasks]


# --------------------------------------------------------------------------
# events
# --------------------------------------------------------------------------
def validate_event(ev):
    e = []
    if not isinstance(ev, dict):
        return ["event: must be a mapping"]
    if not _valid_date(ev.get("ts")):
        e.append("event.ts: invalid or missing timestamp")
    if ev.get("type") not in EVENT_TYPES:
        e.append(f"event.type: required one of {EVENT_TYPES}")
    if "company" in ev and ev["company"] is not None and not isinstance(ev["company"], str):
        e.append("event.company: must be a string")
    if "payload" in ev and ev["payload"] is not None and not isinstance(ev["payload"], dict):
        e.append("event.payload: must be a mapping")
    return e
