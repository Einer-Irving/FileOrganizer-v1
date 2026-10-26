"""Command-line interface: reads the options and runs the right action."""
import argparse
import sys

from . import logs, notify, restore
from .cache import Cache
from .explain import explain
from .mover import Mover
from .organize import organize, tidy_existing
from .sandbox import build_sandbox, reset_sandbox, sandbox_root
from .settings import ConfigError, Settings
from .undo import undo


def parse_args(argv=None):
    p = argparse.ArgumentParser(prog="organizer.py", description="Organize your Downloads folder, with a log and undo.")
    g = p.add_argument_group("running")
    g.add_argument("--dry-run", action="store_true", help="show what would happen, move nothing")
    g.add_argument("-y", "--yes", action="store_true", help="don't ask for confirmation (for scheduled runs)")
    g.add_argument("--tidy", action="store_true", help="sort loose episodes in existing show folders into Season folders")
    g.add_argument("--rescan", action="store_true", help="ignore the saved folder index and re-read everything")
    g.add_argument("--no-notify", action="store_true", help="no desktop notification at the end")
    g.add_argument("-v", "--verbose", action="store_true", help="print extra detail while running")
    u = p.add_argument_group("undo and logs")
    u.add_argument("--undo", nargs="?", const="last", metavar="RUN_ID", help="undo the last run, or the run with this ID")
    u.add_argument("--only", metavar="TEXT", help="with --undo, only restore files whose name contains TEXT")
    u.add_argument("--list", action="store_true", help="list runs that can be undone")
    u.add_argument("--show", nargs="?", const="last", metavar="RUN_ID", help="show everything a run did")
    t = p.add_argument_group("testing")
    t.add_argument("--explain", metavar="NAME", help="show how a file name would be handled (nothing is moved)")
    t.add_argument("--size", type=float, metavar="MB", help="with --explain, pretend the file is this big")
    t.add_argument("--sandbox", action="store_true", help="run any command on a fake test folder instead of your real ones")
    t.add_argument("--sandbox-reset", action="store_true", help="rebuild the fake test folder from scratch (implies --sandbox)")
    p.add_argument("--setup", action="store_true", help="open the settings window (pick folders by clicking)")
    p.add_argument("--restore-points", action="store_true", help="list your saved settings restore points")
    p.add_argument("--restore-settings", type=int, metavar="NUMBER", help="go back to a restore point (number from --restore-points)")
    p.add_argument("--config", action="store_true", help="show where the settings file is")
    return p.parse_args(argv)


def confirm_and_run(s, args, action, verb):
    """Preview first, ask, then do it for real. `action(mover)` does the work."""
    cache = Cache(s, enabled=s["use_cache"] and not args.rescan)
    try:
        if args.dry_run:
            m = Mover(s, cache, dry_run=True, verbose=args.verbose)
            action(m, cache)
            m.print_summary()
            return None
        if args.yes:
            real = Mover(s, cache, dry_run=False, quiet=False, verbose=args.verbose)
        else:
            preview = Mover(s, cache, dry_run=True, verbose=args.verbose)
            action(preview, cache)
            count = preview.stats["moved"] + preview.stats["restored"]
            preview.print_summary()
            if not count:
                return None
            if not sys.stdin.isatty():
                print("\nNothing was changed. Run again with --yes to apply this without being asked.")
                return None
            if input(f"\n{verb} {count} file(s)? [y/N] ").strip().lower() not in ("y", "yes"):
                print("Cancelled. Nothing was changed.")
                return None
            real = Mover(s, cache, dry_run=False, quiet=True, verbose=args.verbose)
        logs.housekeeping(s)
        action(real, cache)
        real.finish()
        real.print_summary()
        return real
    finally:
        cache.save()


def restore_cli(args):
    """List restore points, or go back to one. Works even if the settings file is broken."""
    points = restore.list_restore_points()
    if args.restore_settings is None:
        print(f"Restore points in {restore.restore_dir()}\n")
        if not points:
            print("None yet. One is made automatically each time you save settings.")
        for i, p in enumerate(points, 1):
            print(f"{i:>3}.  {p.when_text:<18} {p.kind_text:<10} {p.title}")
        if points:
            print("\nGo back to one with:  python organizer.py --restore-settings NUMBER")
        return 0
    n = args.restore_settings
    if not 1 <= n <= len(points):
        print(f"Pick a number from 1 to {len(points)} (see --restore-points).")
        return 2
    point = points[n - 1]
    if not args.yes:
        if not sys.stdin.isatty():
            print("Add --yes to restore without being asked.")
            return 2
        if input(f"Restore settings from {point.when_text} ({point.title})? "
                 "Your current settings are saved first. [y/N] ").strip().lower() not in ("y", "yes"):
            print("Cancelled.")
            return 0
    try:
        restore.restore(point)
    except ConfigError as e:
        print(e)
        return 2
    print(f"Restored the settings from {point.when_text}. Your previous settings were saved as a new restore point.")
    return 0


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):          # file names with odd characters must never crash printing
        try:
            stream.reconfigure(errors="replace")
        except (AttributeError, ValueError):
            pass
    args = parse_args(argv)
    if args.restore_points or args.restore_settings is not None:
        return restore_cli(args)
    if args.setup:
        from .setup_window import run_setup
        return run_setup()
    use_sandbox = args.sandbox or args.sandbox_reset

    try:
        probe = Settings()                                         # reads and validates organizer_config.json
        root = sandbox_root(probe) if use_sandbox else None
        s = Settings(sandbox_root=root) if use_sandbox else probe
        if use_sandbox:
            if args.sandbox_reset:
                reset_sandbox(root)
            if not root.exists():
                made = build_sandbox(root)
                print(f"Built the sandbox with {made} fake files in {root}\n")
            print(f"*** SANDBOX MODE: working in {root}, not your real folders ***\n")
        elif not args.config:
            s.check_folders()
    except ConfigError as e:
        print(f"Settings problem: {e}")
        return 2
    except RuntimeError as e:
        print(e)
        return 2

    for note in probe.notes:
        print(note)
    if probe.problems:
        print(f"Problems found in {s.config_path.name}:")
        for item in probe.problems:
            print(f"  - {item}")
        print()

    if args.config:
        print(s.config_path)
        return 0
    if args.explain:
        explain(s, Cache(s, enabled=s["use_cache"]), args.explain, args.size)
        return 0
    if args.list:
        logs.list_runs(s)
        return 0
    if args.show:
        logs.show_run(s, args.show)
        return 0

    if args.undo:
        result = confirm_and_run(s, args, lambda m, c: undo(s, m, args.undo, args.only), "Restore")
    elif args.tidy:
        result = confirm_and_run(s, args, lambda m, c: tidy_existing(s, m, c), "Move")
    else:
        result = confirm_and_run(s, args, lambda m, c: organize(s, m, c), "Move")

    if (result and s["notifications"] and not args.no_notify and not s.sandbox and not args.undo):
        happened = result.stats["moved"] or result.stats["failed"]
        if happened or s["notify_when_nothing_happened"]:
            notify.send("File Organizer", notify.describe(result.stats, len(result.review_items)))
    return 1 if (result and result.stats["failed"]) else 0
