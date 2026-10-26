"""Mover: every file move goes through here, so each one is logged, counted and error-proof."""
import json
import shutil
import time
import traceback
from collections import Counter
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path


def friendly(exc):
    if isinstance(exc, PermissionError):
        return "permission denied (the file is probably open in another program)"
    if isinstance(exc, FileNotFoundError):
        return "the file disappeared before it could be moved"
    if isinstance(exc, OSError) and getattr(exc, "errno", None) == 28:
        return "the disk is full"
    return str(exc) or type(exc).__name__


def unique_path(path):
    """Add (1), (2)... if a file with that name already exists."""
    if not path.exists():
        return path
    n = 1
    while True:
        candidate = path.with_name(f"{path.stem} ({n}){path.suffix}")
        if not candidate.exists():
            return candidate
        n += 1


class Mover:
    def __init__(self, settings, cache, dry_run=False, quiet=False, verbose=False):
        self.s, self.cache = settings, cache
        self.dry_run, self.quiet, self.verbose = dry_run, quiet, verbose
        self.run_id = datetime.now().strftime("%Y%m%d_%H%M%S")
        self.run_log = settings.log_dir / f"run_{self.run_id}.jsonl"   # used by undo and --show
        self.history = settings.log_dir / "history.txt"                # readable log of every run
        self.errors_log = settings.log_dir / "errors.log"              # full error details
        self.stats = Counter()
        self.busy_skipped, self.left_alone, self.review_items, self.failures = [], [], [], []
        self.relocated = set()      # files that were moved out of the library as the 'original' of a duplicate
        self.started = time.time()

    # ---------------------------------------------------------------- output / logging
    def say(self, text):
        if not self.quiet:
            print(text)

    def debug(self, text):
        if self.verbose:
            print(f"  [debug] {text}")

    def log(self, record, text):
        if self.dry_run:
            return
        try:
            self.s.log_dir.mkdir(parents=True, exist_ok=True)
            if record:
                with open(self.run_log, "a", encoding="utf-8") as f:
                    f.write(json.dumps(record) + "\n")
            with open(self.history, "a", encoding="utf-8") as f:
                f.write(text + "\n")
        except OSError as e:
            print(f"Warning: could not write the log ({e})")

    @staticmethod
    def stamp():
        return datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    # ---------------------------------------------------------------- errors
    def fail(self, label, exc):
        reason = friendly(exc)
        self.stats["failed"] += 1
        self.failures.append((label, reason))
        print(f"FAILED: {label}: {reason}")
        self.log(None, f"{self.stamp()} | run {self.run_id} | ERROR {label}: {type(exc).__name__}: {exc}")
        detail = "".join(traceback.format_exception(type(exc), exc, exc.__traceback__))
        if self.verbose:
            print(detail)
        if not self.dry_run:
            try:
                self.s.log_dir.mkdir(parents=True, exist_ok=True)
                with open(self.errors_log, "a", encoding="utf-8") as f:
                    f.write(f"--- {self.stamp()} run {self.run_id}: {label}\n{detail}\n")
            except OSError:
                pass

    @contextmanager
    def guard(self, label):
        """One bad file must never stop the whole run: any error is recorded and we carry on."""
        try:
            yield
        except Exception as e:      # noqa: BLE001 - deliberate catch-all, reported in the summary
            self.fail(label, e)

    # ---------------------------------------------------------------- moving
    def new_dirs_for(self, folder):
        """Folders that don't exist yet along this path, outermost first (skips protected ones)."""
        missing, p = [], folder
        while not p.exists() and p != p.parent:
            missing.append(p)
            p = p.parent
        return [str(d) for d in reversed(missing) if d not in self.s.protected]

    def move(self, src, dst, note=""):
        """Move src to dst and record it. Returns the final path, or None if it failed."""
        created = []
        try:
            if not self.dry_run:
                created = self.new_dirs_for(dst.parent)
                dst.parent.mkdir(parents=True, exist_ok=True)
            dst = unique_path(dst)
            tag = f"   [{note}]" if note else ""
            if self.dry_run:
                self.stats["moved"] += 1
                print(f"[dry run] {src.name}  ->  {dst}{tag}")
                return dst
            shutil.move(str(src), str(dst))
        except Exception as e:      # noqa: BLE001
            for d in reversed(created):
                try:
                    Path(d).rmdir()
                except OSError:
                    pass
            self.fail(src.name, e)
            return None
        self.stats["moved"] += 1
        self.cache.forget(src.parent)
        self.cache.forget(dst.parent)
        now = self.stamp()
        self.log({"type": "move", "time": now, "from": str(src), "to": str(dst), "note": note,
                  "created_dirs": created},
                 f"{now} | run {self.run_id} | {src}  ->  {dst}{tag}"
                 + (f"   (created folders: {', '.join(created)})" if created else ""))
        self.say(f"{src.name}  ->  {dst}{tag}")
        return dst

    # ---------------------------------------------------------------- duplicates
    def find_duplicate(self, src, folder):
        """An identical file already in `folder`, or None. Cheap checks first, full hash last."""
        if not folder.is_dir():
            return None
        try:
            size = src.stat().st_size
            if size == 0:
                return None
            sig = None
            for cand in folder.iterdir():
                if not cand.is_file() or cand.stat().st_size != size:
                    continue
                if sig is None:
                    sig = self.cache.quick_signature(src, size)
                if self.cache.quick_signature(cand, size) != sig:
                    continue
                if self.cache.full_hash(src) == self.cache.full_hash(cand):
                    return cand
        except OSError as e:
            self.debug(f"duplicate check skipped for {src.name}: {e}")
        return None

    def duplicate_name(self, name):
        """'report.pdf' -> 'report (duplicate).pdf' (or '(duplicate 2)' ...) inside the Duplicates folder."""
        p = Path(name)
        folder = self.s.duplicates_dir
        candidate = f"{p.stem} (duplicate){p.suffix}"
        n = 2
        while (folder / candidate).exists():
            candidate = f"{p.stem} (duplicate {n}){p.suffix}"
            n += 1
        return folder / candidate

    def place(self, src, dst, note=""):
        """Move src to dst, unless an identical file is already there.

        Duplicates: in the default mode BOTH files go to the Duplicates folder, so you can compare them.
        The file that was already in place keeps its name; the newcomer is renamed '... (duplicate)'.
        Returns the final path, or None if the file was treated as a duplicate (or failed).
        """
        mode = self.s["duplicate_mode"]
        dup = self.find_duplicate(src, dst.parent)
        already_set_aside = False
        if not dup and mode == "move_both":
            dup = self.find_duplicate(src, self.s.duplicates_dir)    # a 3rd copy of something already set aside
            already_set_aside = dup is not None
        if not dup:
            return self.move(src, dst, note)

        self.stats["duplicates"] += 1
        if mode == "leave":
            self.say(f"Duplicate left in place: {src.name}  (same as {dup})")
            return None
        if mode == "move_both" and not already_set_aside:
            if self.move(dup, self.s.duplicates_dir / dup.name, f"duplicate pair: original of '{src.name}'"):
                self.relocated.add(dup)
        self.move(src, self.duplicate_name(src.name), f"duplicate of '{dup.name}'")
        return None

    # ---------------------------------------------------------------- end of run
    def finish(self):
        """Store the summary next to the moves so --show and --list can display it."""
        if self.dry_run or not self.stats["moved"]:
            return
        counts = {k: v for k, v in self.stats.items() if v}
        self.log({"type": "summary", "time": self.stamp(), "counts": counts,
                  "failures": [list(f) for f in self.failures]},
                 f"{self.stamp()} | run {self.run_id} | SUMMARY: "
                 + ", ".join(f"{k}={v}" for k, v in counts.items()))

    def print_summary(self):
        label = " (dry run: nothing was moved)" if self.dry_run else ""
        print("\n" + "=" * 54)
        print(f"Summary{label}")
        rows = [("Files moved", "moved"), ("  of which series episodes", "series"),
                ("Subtitles matched and renamed", "subs_matched"),
                ("Subtitles sent to review", "subs_review"),
                ("Subtitles with no match", "subs_unmatched"),
                ("Lyrics (.lrc) matched", "lrc_matched"),
                ("Duplicate files found", "duplicates"), ("Junk files set aside", "junk"),
                ("Old installers set aside", "old_installers"),
                ("Emptied folders removed", "folders_removed"),
                ("Leftover system files removed", "system_removed"),
                ("Files restored", "restored"),
                ("Hidden/system files ignored", "ignored"), ("FAILED", "failed")]
        shown = False
        for text, key in rows:
            if self.stats[key]:
                print(f"  {text}: {self.stats[key]}")
                shown = True
        if not shown:
            print("  Nothing to do.")
        sections = (("Failed (see errors.log for details)", [f"{n}: {r}" for n, r in self.failures]),
                    (f"Check these subtitles (in '{self.s.review_name}')", self.review_items),
                    ("Skipped, still downloading", self.busy_skipped),
                    ("Folders left alone", self.left_alone))
        for title, items in sections:
            if items:
                print(f"\n{title}:")
                for item in items[:10]:
                    print(f"  - {item}")
                if len(items) > 10:
                    print(f"  ...and {len(items) - 10} more")
        if self.stats["duplicates"] and self.s["duplicate_mode"] != "leave":
            print(f"\nDuplicates are in: {self.s.duplicates_dir}")
        if self.verbose:
            print(f"\n  [debug] folder index: {self.cache.hits} reused, {self.cache.misses} re-read")
        print(f"\nTook {time.time() - self.started:.1f}s")
