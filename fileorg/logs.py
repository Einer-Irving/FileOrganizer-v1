"""Reading, listing and tidying the run logs."""
import json
import time
from pathlib import Path


def read_records(path):
    out = []
    try:
        with open(path, encoding="utf-8") as f:
            for line in f:
                try:
                    out.append(json.loads(line))
                except ValueError:
                    continue
    except OSError:
        pass
    return out


def run_files(s):
    return sorted(s.log_dir.glob("run_*.jsonl")) if s.log_dir.exists() else []


def find_run(s, which):
    """Path of a run log ('last' or a run ID, also finds runs already undone), or None."""
    if which == "last":
        runs = run_files(s)
        return runs[-1] if runs else None
    for suffix in (".jsonl", ".jsonl.undone"):
        p = s.log_dir / f"run_{which}{suffix}"
        if p.exists():
            return p
    return None


def move_records(path):
    return [r for r in read_records(path) if r.get("type", "move") == "move"]


def list_runs(s):
    runs = run_files(s)
    if not runs:
        print("No undoable runs found.")
        return
    print("Run ID              Moves  Notes")
    for r in runs:
        recs = read_records(r)
        moves = sum(1 for x in recs if x.get("type", "move") == "move")
        summary = next((x for x in recs if x.get("type") == "summary"), None)
        failed = summary["counts"].get("failed", 0) if summary else 0
        extra = f"{failed} failed" if failed else ""
        print(f"{r.stem.replace('run_', ''):<19} {moves:>5}  {extra}")


def show_run(s, which):
    path = find_run(s, which)
    if not path:
        print("No such run. Use --list to see the runs.")
        return
    recs = read_records(path)
    undone = " (already undone)" if path.name.endswith(".undone") else ""
    print(f"Run {path.stem.replace('run_', '').replace('.jsonl', '')}{undone}\n")
    for r in recs:
        if r.get("type", "move") == "move":
            note = f"   [{r['note']}]" if r.get("note") else ""
            print(f"{r['time'][11:]}  {r['from']}\n          -> {r['to']}{note}")
    summary = next((x for x in recs if x.get("type") == "summary"), None)
    if summary:
        print("\nSummary: " + ", ".join(f"{k}={v}" for k, v in summary["counts"].items()))
        for name, reason in summary.get("failures", []):
            print(f"  FAILED {name}: {reason}")


def housekeeping(s):
    """Delete run logs older than 'keep_logs_days' and rotate a huge history file."""
    if not s.log_dir.exists():
        return
    days = s["keep_logs_days"]
    if days:
        cutoff = time.time() - days * 86400
        for p in s.log_dir.glob("run_*.jsonl*"):
            try:
                if p.stat().st_mtime < cutoff:
                    p.unlink()
            except OSError:
                pass
    hist = s.log_dir / "history.txt"
    try:
        if hist.exists() and hist.stat().st_size > 2 * 1024 * 1024:
            hist.replace(s.log_dir / "history.old.txt")
    except OSError:
        pass
