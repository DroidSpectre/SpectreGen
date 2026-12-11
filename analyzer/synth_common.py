"""Shared helpers for synthetic pipeline. Stdlib only, offline."""
import hashlib, re
from pathlib import Path

ROOT = Path("/root/SpectreGen")
SYNTH = ROOT / "releases/SGE-V1-synth"
SNAP = SYNTH / "raw-snapshot-synth"
EXTRACTED = SYNTH / "extracted"
DATASET = SYNTH / "dataset"
REPORTS = SYNTH / "reports"

TOOL_CAP = 8000

# Order matters: full PEM blocks first, then bare headers, then token shapes.
_PATTERNS = [
    (re.compile(r"-----BEGIN [^-]+PRIVATE KEY-----.*?-----END [^-]+PRIVATE KEY-----", re.S), "[REDACTED_PRIVATE_KEY]"),
    (re.compile(r"BEGIN [A-Z ]*PRIVATE KEY"), "[REDACTED_PRIVATE_KEY_HEADER]"),
    (re.compile(r"ghp_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]+"), "[REDACTED_GITHUB_TOKEN]"),
    (re.compile(r"sk-[A-Za-z0-9_\-]{8,}"), "[REDACTED_API_KEY]"),
    (re.compile(r"(?i)\b(api[_-]?key|token|secret|password|authorization)\b\s*[:=]\s*\S+"), r"\1=[REDACTED]"),
    (re.compile(r"latchkey://pair\?[^\s\"']+"), "[REDACTED_PAIRING_LINK]"),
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

def norm(s):
    return " ".join((s or "").strip().lower().split())

def sha_norm(s):
    return hashlib.sha256(norm(s).encode("utf-8", errors="ignore")).hexdigest()

def sha_text(s):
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

def cap_text(s, cap=TOOL_CAP):
    if len(s) <= cap:
        return s, False
    head = cap // 2
    tail = cap - head
    return s[:head] + f"\n[...TRUNCATED {len(s)-cap} chars omitted...]\n" + s[-tail:], True
