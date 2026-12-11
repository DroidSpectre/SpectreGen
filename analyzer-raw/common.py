"""Shared helpers: paths, redaction, hashing, length stats. Stdlib only, offline."""
import hashlib, re, statistics
from pathlib import Path

ROOT = Path("/root/WORK-LOGS-DATASET")
SNAP = ROOT / "raw-snapshot"
EXTRACTED = ROOT / "extracted"
DATASET = ROOT / "dataset"
REPORTS = ROOT / "reports"

MAIN_DB = SNAP / "opencode.db"
BACKUP_DB = SNAP / "backup-20261004" / "opencode.db"
CODEX_SESSIONS = SNAP / "codex" / "sessions"
CODEX_STATE = SNAP / "codex" / "state_5.sqlite"
CODEX_THREADHIST = SNAP / "codex" / "thread_history_1.sqlite"
CODEX_LOES = SNAP / "codex" / "logs_2.sqlite"

# --- redaction: keys / tokens / credential material (conservative, offline) ---
# Order matters: full PEM blocks first, then bare headers, then token shapes.
# Bare-header rule catches truncated/discussed keys (BEGIN without END in same chunk).
_PATTERNS = [
    (re.compile(r"-----BEGIN [^-]+PRIVATE KEY-----.*?-----END [^-]+PRIVATE KEY-----", re.S), "[REDACTED_PRIVATE_KEY]"),
    (re.compile(r"BEGIN [A-Z ]*PRIVATE KEY"), "[REDACTED_PRIVATE_KEY_HEADER]"),
    (re.compile(r"ghp_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]+"), "[REDACTED_GITHUB_TOKEN]"),
    (re.compile(r"sk-[A-Za-z0-9_\-]{8,}"), "[REDACTED_API_KEY]"),
    (re.compile(r"(?i)\b(api[_-]?key|token|secret|password|authorization)\b\s*[:=]\s*\S+"), r"\1=[REDACTED]"),
    (re.compile(r"latchkey://pair\?[^\s\"']+"), "[REDACTED_PAIRING_LINK]"),
    (re.compile(r"\b[0-9a-f]{32,}:[0-9a-f]{8,}\b"), "[REDACTED]"),
    # Personal email addresses (hardline, Dec 2026): transcripts embed git
    # Author:/committer lines verbatim; any x@y.z shape is scrubbed except
    # the GitHub noreply relay domain (public-by-design identity).
    (re.compile(r"[A-Za-z0-9._%+\-]+@(?!(?:[A-Za-z0-9-]+\.)*users\.noreply\.github\.com\b|[A-Za-z0-9-]+\.noreply\.github\.com\b)(?:[A-Za-z0-9-]+\.)+[A-Za-z]{2,}"), "[REDACTED_EMAIL]"),
]

def redact(text):
    if not isinstance(text, str):
        return text
    out = text
    for pat, repl in _PATTERNS:
        out = pat.sub(repl, out)
    return out

def redact_obj(obj):
    if isinstance(obj, str):
        return redact(obj)
    if isinstance(obj, dict):
        return {k: redact_obj(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [redact_obj(v) for v in obj]
    return obj

def sha256_text(s):
    return hashlib.sha256((s or "").encode("utf-8", errors="ignore")).hexdigest()

def percentile(sorted_vals, q):
    if not sorted_vals:
        return 0
    return sorted_vals[min(len(sorted_vals) - 1, int(len(sorted_vals) * q))]

def len_stats(vals):
    vals = [v or 0 for v in vals]
    if not vals:
        return {"n": 0, "total": 0, "p50": 0, "p90": 0, "p99": 0, "max": 0}
    s = sorted(vals)
    return {"n": len(vals), "total": sum(vals), "p50": percentile(s, .5),
            "p90": percentile(s, .9), "p99": percentile(s, .99), "max": s[-1]}

TOOL_CAP = 8000          # chars; head 4000 + tail 4000 with marker (see build.py)
REASONING_FLOOR = 200    # chars; shorter traces dropped from reasoning view
