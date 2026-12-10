"""Extract OpenCode + Codex from snapshot into extracted/*.jsonl. Redacts secrets."""
import json, sqlite3, sys, hashlib
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from common import MAIN_DB, BACKUP_DB, CODEX_SESSIONS, EXTRACTED, redact, redact_obj, sha256_text

def extract_db(db, source, parts_f, sessions_f, messages_f):
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True, timeout=30)
    cur = con.cursor()
    n_sess = n_msg = n_part = 0
    cur.execute("SELECT id, project_id, parent_id, slug, directory, title, version, agent, model,"
                " tokens_input, tokens_output, tokens_reasoning, tokens_cache_read, tokens_cache_write,"
                " cost, summary_additions, summary_deletions, summary_files, time_created, time_updated FROM session")
    for r in cur.fetchall():
        rec = {"source": source, "id": r[0], "project_id": r[1], "parent_id": r[2], "slug": r[3],
               "directory": r[4], "title": redact(r[5] or ""), "version": r[6], "agent": r[7], "model": r[8],
               "tokens_input": r[9], "tokens_output": r[10], "tokens_reasoning": r[11],
               "tokens_cache_read": r[12], "tokens_cache_write": r[13], "cost": r[14],
               "summary_additions": r[15], "summary_deletions": r[16], "summary_files": r[17],
               "time_created": r[18], "time_updated": r[19]}
        sessions_f.write(json.dumps(rec, ensure_ascii=False) + "\n"); n_sess += 1
    cur.execute("SELECT id, session_id, time_created, time_updated, data FROM message")
    for mid, sid, tc, tu, data in cur.fetchall():
        try: d = json.loads(data)
        except Exception: continue
        rec = {"source": source, "id": mid, "session_id": sid, "time_created": tc, "time_updated": tu,
               "role": d.get("role"), "agent": d.get("agent"), "modelID": d.get("modelID"),
               "model_provider": (d.get("model") or {}).get("providerID") if isinstance(d.get("model"), dict) else d.get("model"),
               "data": redact_obj(d)}
        messages_f.write(json.dumps(rec, ensure_ascii=False) + "\n"); n_msg += 1
    cur.execute("SELECT id, message_id, session_id, time_created, time_updated, data FROM part")
    for pid, mid, sid, tc, tu, data in cur.fetchall():
        try: d = json.loads(data)
        except Exception: continue
        ptype = d.get("type", "?")
        rec = {"source": source, "id": pid, "message_id": mid, "session_id": sid,
               "time_created": tc, "time_updated": tu, "type": ptype}
        if ptype == "text":
            rec["text"] = redact(d.get("text") or "")
            rec["chars"] = len(rec["text"])
        elif ptype == "reasoning":
            rec["text"] = redact(d.get("text") or "")
            rec["chars"] = len(rec["text"])
        elif ptype == "tool":
            st = d.get("state") or {}
            inp = redact_obj(st.get("input"))
            outv = st.get("output")
            out_s = outv if isinstance(outv, str) else json.dumps(outv, ensure_ascii=False) if outv is not None else ""
            out_s = redact(out_s)
            rec.update({"tool": d.get("tool"), "callID": d.get("callID"), "status": st.get("status"),
                        "title": redact(st.get("title") or ""), "input": inp,
                        "output": out_s, "output_chars": len(out_s),
                        "output_sha256": sha256_text(out_s)})
        elif ptype == "step-finish":
            rec["tokens"] = d.get("tokens"); rec["cost"] = d.get("cost"); rec["reason"] = d.get("reason")
        elif ptype == "compaction":
            rec["data"] = redact_obj(d)
        else:
            # step-start and anything else: keep minimal (no body needed)
            rec["data_keys"] = sorted(d.keys())
        parts_f.write(json.dumps(rec, ensure_ascii=False) + "\n"); n_part += 1
    con.close()
    return n_sess, n_msg, n_part

def extract_codex(out_f):
    n = 0
    for p in sorted(CODEX_SESSIONS.rglob("*.jsonl")):
        sid = p.stem
        for i, line in enumerate(open(p, errors="ignore")):
            try: o = json.loads(line)
            except Exception: continue
            rec = {"source": "codex", "file": p.name, "ordinal": o.get("ordinal", i),
                   "timestamp": o.get("timestamp"), "type": o.get("type"),
                   "payload": redact_obj(o.get("payload") or {})}
            out_f.write(json.dumps(rec, ensure_ascii=False) + "\n"); n += 1
    return n

def main():
    EXTRACTED.mkdir(parents=True, exist_ok=True)
    with open(EXTRACTED / "sessions.jsonl", "w") as sf, \
         open(EXTRACTED / "messages.jsonl", "w") as mf, \
         open(EXTRACTED / "parts.jsonl", "w") as pf:
        s1 = extract_db(MAIN_DB, "opencode-main", pf, sf, mf)
        s2 = extract_db(BACKUP_DB, "opencode-backup-oct", pf, sf, mf)
    with open(EXTRACTED / "codex_rollouts.jsonl", "w") as cf:
        ncodex = extract_codex(cf)
    print(f"opencode-main sessions/messages/parts: {s1}")
    print(f"opencode-backup-oct sessions/messages/parts: {s2}")
    print(f"codex rollout lines: {ncodex}")
    print("wrote extracted/sessions.jsonl messages.jsonl parts.jsonl codex_rollouts.jsonl")

if __name__ == "__main__":
    main()
