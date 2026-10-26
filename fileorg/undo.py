"""Undo a whole run, or just the files whose name contains some text."""
import shutil
from pathlib import Path

from .logs import find_run, move_records
from .mover import unique_path


def remove_empty_dirs(records, s, mover, log_name):
    """Delete folders the run created, but only if they are empty now. Libraries are never touched."""
    dirs = {Path(d) for r in records for d in r.get("created_dirs", [])}
    for d in sorted(dirs, key=lambda p: len(p.parts), reverse=True):      # deepest first
        if not d.is_dir() or d in s.protected:
            continue
        if mover.dry_run:
            print(f"[dry run] would remove folder if empty: {d}")
            continue
        if any(d.iterdir()):
            print(f"Kept folder (not empty): {d}")
            continue
        try:
            d.rmdir()
        except OSError:
            continue
        mover.log(None, f"{mover.stamp()} | UNDO {log_name} | removed empty folder {d}")
        print(f"Removed empty folder: {d}")


def undo(s, mover, which, only):
    log = find_run(s, which)
    if not log or log.name.endswith(".undone"):
        print("No undoable run found." if which == "last" else f"No undoable run called {which}. Use --list.")
        return
    records = move_records(log)
    if only:
        needle = only.lower()
        records = [r for r in records
                   if needle in Path(r["to"]).name.lower() or needle in Path(r["from"]).name.lower()]
        if not records:
            print(f"Nothing in that run matches '{only}'.")
            return

    for r in reversed(records):                       # newest first, so renames unwind correctly
        current, original = Path(r["to"]), Path(r["from"])
        with mover.guard(current.name):
            if not current.exists():
                print(f"Skipped (no longer there): {current}")
                continue
            if mover.dry_run:
                print(f"[dry run] would restore {current.name}  ->  {original}")
                mover.stats["restored"] += 1
                continue
            original.parent.mkdir(parents=True, exist_ok=True)     # also recreates emptied source folders
            restored = unique_path(original)
            shutil.move(str(current), str(restored))
            mover.cache.forget(current.parent)
            mover.cache.forget(restored.parent)
            mover.stats["restored"] += 1
            mover.log(None, f"{mover.stamp()} | UNDO {log.stem} | {current}  ->  {restored}")
            mover.say(f"Restored: {current.name}  ->  {restored}")

    remove_empty_dirs(records, s, mover, log.stem)
    if not only and not mover.dry_run and not mover.stats["failed"]:
        log.rename(log.with_name(log.name + ".undone"))
