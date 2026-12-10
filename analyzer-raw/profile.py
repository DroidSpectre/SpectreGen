"""Profile the frozen snapshot. Read-only. Writes reports/profile.json + profile.md."""
import json, sqlite3, collections, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from common import MAIN_DB, BACKUP_DB, CODEX_SESSIONS, CODEX_THREADHIST, CODEX_STATE, REPORTS, len_stats

def profile_opencode(db, label):
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True, timeout=15)
    cur = con.cursor()
    out = {"db": label}
    cur.execute("SELECT COUNT(*), COALESCE(SUM(tokens_input),0), COALESCE(SUM(tokens_output),0),"
                " COALESCE(SUM(tokens_reasoning),0), COALESCE(SUM(tokens_cache_read),0),"
                " COALESCE(SUM(cost),0), MIN(time_created), MAX(time_updated) FROM session")
    r = cur.fetchone()
    out["sessions"] = {"count": r[0], "tokens_input": r[1], "tokens_output": r[2],
                       "tokens_reasoning": r[3], "tokens_cache_read": r[4], "cost": r[5],
                       "t_created": r[6], "t_updated": r[7]}
    cur.execute("SELECT COUNT(*), SUM(parent_id IS NULL), SUM(parent_id IS NOT NULL) FROM session")
    out["root_child"] = cur.fetchone()
    cur.execute("SELECT agent, COUNT(*) FROM session GROUP BY agent")
    out["by_agent"] = cur.fetchall()
    cur.execute("SELECT COUNT(*) FROM message")
    out["messages"] = cur.fetchone()[0]
    cur.execute("SELECT json_extract(data,'$.role'), COUNT(*) FROM message GROUP BY 1")
    out["by_role"] = cur.fetchall()
    cur.execute("SELECT COUNT(*) FROM part")
    out["parts"] = cur.fetchone()[0]
    cur.execute("SELECT json_extract(data,'$.type') t, COUNT(*), COALESCE(SUM(LENGTH(data)),0) FROM part GROUP BY t ORDER BY 2 DESC")
    out["parts_by_type"] = cur.fetchall()
    cur.execute("SELECT json_extract(data,'$.tool') tool, COUNT(*), COALESCE(SUM(LENGTH(data)),0) FROM part WHERE json_extract(data,'$.type')='tool' GROUP BY tool ORDER BY 2 DESC")
    out["tools"] = cur.fetchall()
    cur.execute("SELECT json_extract(data,'$.state.status') s, COUNT(*) FROM part WHERE json_extract(data,'$.type')='tool' GROUP BY s")
    out["tool_status"] = cur.fetchall()
    # payload text lengths
    for t in ("text", "reasoning"):
        cur.execute("SELECT LENGTH(COALESCE(json_extract(data,'$.text'),'')) FROM part WHERE json_extract(data,'$.type')=?", (t,))
        out[f"{t}_chars"] = len_stats([x[0] for x in cur.fetchall()])
    cur.execute("SELECT LENGTH(COALESCE(json_extract(data,'$.state.output'),'')) FROM part WHERE json_extract(data,'$.type')='tool'")
    out["tool_output_chars"] = len_stats([x[0] for x in cur.fetchall()])
    # codex-style token sums from step-finish
    for f in ("input", "output", "reasoning"):
        cur.execute(f"SELECT COALESCE(SUM(json_extract(data,'$.tokens.{f}')),0) FROM part WHERE json_extract(data,'$.type')='step-finish'")
        out[f"step_finish_{f}"] = cur.fetchone()[0]
    con.close()
    return out

def profile_codex():
    out = {}
    files = sorted(CODEX_SESSIONS.rglob("*.jsonl"))
    kinds = collections.Counter()
    tot_lines = tot_bytes = 0
    per_file = []
    for p in files:
        n = 0
        for line in open(p, errors="ignore"):
            n += 1
            try:
                kinds[json.loads(line).get("type", "?")] += 1
            except Exception:
                kinds["<bad>"] += 1
        per_file.append({"path": str(p), "bytes": p.stat().st_size, "lines": n})
        tot_lines += n; tot_bytes += p.stat().st_size
    out["rollouts"] = {"files": len(files), "lines": tot_lines, "bytes": tot_bytes, "kinds": dict(kinds), "per_file": per_file}
    con = sqlite3.connect(f"file:{CODEX_THREADHIST}?mode=ro", uri=True, timeout=10)
    cur = con.cursor()
    cur.execute("SELECT item_type, COUNT(*) FROM thread_items GROUP BY item_type")
    out["thread_items"] = cur.fetchall()
    cur.execute("SELECT COUNT(*) FROM thread_turns")
    out["thread_turns"] = cur.fetchone()[0]
    con.close()
    con = sqlite3.connect(f"file:{CODEX_STATE}?mode=ro", uri=True, timeout=10)
    cur = con.cursor()
    cur.execute("SELECT COUNT(*), COALESCE(SUM(tokens_used),0) FROM threads")
    out["threads"] = cur.fetchone()
    con.close()
    return out

def main():
    rep = {"opencode_main": profile_opencode(MAIN_DB, "main"),
           "opencode_backup": profile_opencode(BACKUP_DB, "backup-oct"),
           "codex": profile_codex()}
    REPORTS.mkdir(parents=True, exist_ok=True)
    (REPORTS / "profile.json").write_text(json.dumps(rep, indent=2, default=str))
    lines = ["# Profile (frozen snapshot)", ""]
    for k in ("opencode_main", "opencode_backup"):
        v = rep[k]
        lines += [f"## {k}", f"- sessions: {v['sessions']['count']} (root/child {v['root_child'][1]}/{v['root_child'][2]})",
                  f"- tokens in/out/reason/cache-read: {v['sessions']['tokens_input']} / {v['sessions']['tokens_output']} / {v['sessions']['tokens_reasoning']} / {v['sessions']['tokens_cache_read']}",
                  f"- messages: {v['messages']} {v['by_role']}  parts: {v['parts']}",
                  f"- parts by type: {v['parts_by_type']}",
                  f"- tools: {v['tools']}",
                  f"- tool status: {v['tool_status']}",
                  f"- text chars: {v['text_chars']}", f"- reasoning chars: {v['reasoning_chars']}",
                  f"- tool output chars: {v['tool_output_chars']}", ""]
    c = rep["codex"]
    lines += ["## codex", f"- rollouts: {c['rollouts']['files']} files, {c['rollouts']['lines']} lines, {c['rollouts']['bytes']} bytes, kinds={c['rollouts']['kinds']}",
              f"- thread_items: {c['thread_items']}; threads: {c['threads']}"]
    (REPORTS / "profile.md").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))

if __name__ == "__main__":
    main()
