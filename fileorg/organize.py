"""The organizing run itself, plus the one-off tidy of existing show folders."""
import os
from pathlib import Path

from .fsutil import folder_skip_reason, is_busy, is_ignored, is_own, walk_files
from .matching import best_match, split_subtitle_name
from .rules import destination_for, file_age_ts, is_old_installer, junk_reason
from .series import plan_series_folders, series_destination, series_info, show_folders


def relative_parents(path, s):
    """Folder names between Downloads and the file, nearest first. () for files directly in Downloads."""
    try:
        return tuple(reversed(path.relative_to(s.downloads).parts[:-1]))
    except ValueError:
        return ()


def batch_group(path, s):
    """The top-level Downloads folder a file came from (one torrent = one group), or None."""
    try:
        rel = path.relative_to(s.downloads)
    except ValueError:
        return None
    return rel.parts[0] if len(rel.parts) > 1 else None


# ---------------------------------------------------------------- collecting

def collect_files(s, mover):
    """Files to organize: loose files in Downloads plus the contents of safe subfolders."""
    files, sweep_dirs = [], []
    for item in sorted(s.downloads.iterdir()):
        with mover.guard(item.name):
            if is_own(item, s):
                continue
            if is_ignored(item, s):
                mover.stats["ignored"] += 1
                mover.debug(f"ignored (hidden/system): {item.name}")
                continue
            if item.is_file():
                if is_busy(item, s):
                    mover.busy_skipped.append(item.name)
                    continue
                files.append(item)
            elif item.is_dir() and s["scan_subfolders"]:
                if item.name in s["ignored_folders"]:
                    mover.debug(f"folder on your ignore list: {item.name}")
                    continue
                reason = folder_skip_reason(item, s)
                if reason:
                    mover.left_alone.append(f"{item.name} ({reason})")
                    continue
                inside = list(walk_files(item, s))
                if inside:
                    files.extend(inside)
                    sweep_dirs.append(item)
    return files, sweep_dirs


def prune_empty(folder, s, mover):
    """Remove a folder once everything inside has been moved out (deepest folders first)."""
    for dirpath, _, _ in os.walk(folder, topdown=False):
        d = Path(dirpath)
        try:
            names = os.listdir(d)
            if (names and s["remove_leftover_system_files"]
                    and all(n.lower() in s.ignored_names for n in names)):
                for n in names:           # only Thumbs.db / desktop.ini style leftovers
                    (d / n).unlink()
                    mover.stats["system_removed"] += 1
            d.rmdir()
        except OSError:
            pass                          # not empty: leave it
    if folder.exists():
        return False
    mover.log(None, f"{mover.stamp()} | run {mover.run_id} | removed emptied folder {folder}")
    mover.say(f"Removed emptied folder: {folder}")
    return True


def sweep_old_installers(s, mover):
    """Installers already filed in Executables that have since passed the age limit."""
    folder = s.folders["Executables"]
    if not folder.is_dir():
        return
    for f in sorted(folder.iterdir()):
        with mover.guard(f.name):
            if f.is_file() and is_old_installer(f.name, file_age_ts(f.stat(), s), s):
                if mover.move(f, s.old_installers_dir / f.name,
                              f"installer older than {s['old_installer_days']} days"):
                    mover.stats["old_installers"] += 1


# ---------------------------------------------------------------- the run

def organize(s, mover, cache):
    files, sweep_dirs = collect_files(s, mover)

    junk, subtitles, lyrics, others = [], [], [], []
    for f in files:
        with mover.guard(f.name):
            reason = junk_reason(f.name, f.stat().st_size, s)
            ext = f.suffix.lower()
            if reason:
                junk.append((f, reason))
            elif ext in s.subtitle_exts:
                subtitles.append(f)
            elif ext in s.lyrics_exts:
                lyrics.append(f)
            else:
                others.append(f)

    # 1) junk
    for f, reason in junk:
        with mover.guard(f.name):
            if mover.move(f, s.junk_dir / f.name, f"junk: {reason}"):
                mover.stats["junk"] += 1

    # 2) everything else (series get show / season folders)
    items = [(f, relative_parents(f, s)) for f in others if f.suffix.lower() in s.video_exts]
    series_map = plan_series_folders(items, s)
    moved_videos, moved_audio, group_of = [], [], {}
    for file in others:
        with mover.guard(file.name):
            if file in series_map:
                folder, season, source = series_map[file]
                note = (f"series '{folder}', " + (f"season {season}" if season is not None else "no season tag")
                        + f", name from {source}")
                final = mover.place(file, series_destination(folder, season, s) / file.name, note)
                if final:
                    mover.stats["series"] += 1
            else:
                st = file.stat()
                dest = destination_for(file.name, st.st_size, file_age_ts(st, s), s)
                final = mover.place(file, dest / file.name)
            if final:
                group_of[final] = batch_group(file, s)
                if final.suffix.lower() in s.video_exts:
                    moved_videos.append(final)
                elif final.suffix.lower() in s.audio_exts:
                    moved_audio.append(final)

    # originals that were moved out of the library as part of a duplicate pair can't be matched any more
    moved_videos = [v for v in moved_videos if v not in mover.relocated]
    moved_audio = [a for a in moved_audio if a not in mover.relocated]

    # 3) subtitles: rename to match the video (keeping .en / .forced tags), or send to review
    existing_videos = cache.walk_files(s.videos_lib, s.video_exts)
    all_videos = moved_videos + [v for v in existing_videos if v not in moved_videos]
    for sub in subtitles:
        with mover.guard(sub.name):
            base, tags = split_subtitle_name(sub.stem, s)
            group = batch_group(sub, s)
            pool = [v for v in moved_videos if group and group_of.get(v) == group] or all_videos
            match, score = best_match(base, pool)
            if match and score >= s["subtitle_review_threshold"]:
                target = match.parent / f"{match.stem}{tags}{sub.suffix.lower()}"
                if mover.place(sub, target, f"matched to '{match.name}', score {score:.2f}"):
                    mover.stats["subs_matched"] += 1
            elif match and score >= s["subtitle_match_threshold"]:
                note = f"uncertain: maybe '{match.name}', score {score:.2f}"
                if mover.place(sub, s.review_dir / sub.name, note):
                    mover.stats["subs_review"] += 1
                    mover.review_items.append(f"{sub.name}  ->  maybe '{match.name}' (score {score:.2f})")
            else:
                if mover.place(sub, s.videos_lib / sub.name, f"no match, best score {score:.2f}"):
                    mover.stats["subs_unmatched"] += 1

    # 4) lyrics (.lrc): rename to match the song and sit next to it
    existing_audio = cache.walk_files(s.music, s.audio_exts)
    all_audio = moved_audio + [a for a in existing_audio if a not in moved_audio]
    for lrc in lyrics:
        with mover.guard(lrc.name):
            group = batch_group(lrc, s)
            pool = [a for a in moved_audio if group and group_of.get(a) == group] or all_audio
            match, score = best_match(lrc.stem, pool, check_episodes=False)
            if match and score >= s["lyrics_match_threshold"]:
                target = match.parent / f"{match.stem}{lrc.suffix.lower()}"
                if mover.place(lrc, target, f"lyrics matched to '{match.name}', score {score:.2f}"):
                    mover.stats["lrc_matched"] += 1
            else:
                mover.place(lrc, s.folders["Audio"] / lrc.name, "lyrics, no match")

    # 5) old installers already filed, then folders that are now empty
    sweep_old_installers(s, mover)
    if not mover.dry_run:
        for d in sweep_dirs:
            with mover.guard(d.name):
                if prune_empty(d, s, mover):
                    mover.stats["folders_removed"] += 1


# ---------------------------------------------------------------- tidy

def tidy_existing(s, mover, cache):
    """Move loose episodes (and their subtitles) in existing show folders into Season N subfolders."""
    if not s.videos_lib.exists():
        print("No Videos library found.")
        return
    for show in show_folders(s):
        with mover.guard(show.name):
            loose = [f for f in show.iterdir() if f.is_file()]
            videos = [f for f in loose if f.suffix.lower() in s.video_exts]
            subs = [f for f in loose if f.suffix.lower() in s.subtitle_exts]

            season_of = {}
            for v in videos:
                info = series_info(v.stem)
                if info and info[1] is not None:
                    season_of[v.stem] = info[1]

            for v in videos:
                season = season_of.get(v.stem)
                if season is not None:            # no season tag: stays in the show folder root
                    with mover.guard(v.name):
                        mover.move(v, show / f"Season {season}" / v.name, f"tidy: season {season}")

            for sub in subs:
                with mover.guard(sub.name):
                    base, _ = split_subtitle_name(sub.stem, s)
                    season = season_of.get(base)
                    if season is None:
                        info = series_info(base)
                        season = info[1] if info else None
                    if season is not None:
                        mover.move(sub, show / f"Season {season}" / sub.name, f"tidy: season {season}")
