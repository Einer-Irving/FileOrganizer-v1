"""--explain: show how one file name would be treated, without moving anything."""
import time
from pathlib import Path

from .fsutil import is_ignored_name
from .matching import rank_matches, split_subtitle_name
from .rules import destination_for, file_age_ts, goes_to_root, is_old_installer, junk_reason, stable_roll
from .series import plan_series_folders, series_destination, series_for


def _resolve(arg, s):
    """(name, parents, real_path_or_None). A folder in front of the name counts as context."""
    p = Path(arg)
    if p.is_absolute():
        try:
            parents = tuple(reversed(p.relative_to(s.downloads).parts[:-1]))
        except ValueError:
            parents = ()
        return p.name, parents, (p if p.is_file() else None)
    parents = tuple(reversed(p.parts[:-1]))
    candidate = s.downloads / p
    return p.name, parents, (candidate if candidate.is_file() else None)


def explain(s, cache, arg, size_mb=None):
    name, parents, real = _resolve(arg, s)
    ext = Path(name).suffix.lower()
    size = newest = None
    if real:
        st = real.stat()
        size, newest = st.st_size, file_age_ts(st, s)
    if size_mb is not None:
        size = int(size_mb * 1024 * 1024)

    def line(label, text):
        print(f"  {label:<18}{text}")

    print(f"\nFile: {name}")
    if parents:
        line("Folder context:", " / ".join(reversed(parents)))
    line("Found on disk:", f"yes, {size / 1024 / 1024:.1f} MB" if real else "no (judging by name only)")
    if size is None:
        line("Size:", "unknown. Add --size 500 to test the size rules")
    print()

    if is_ignored_name(name, s):
        line("Result:", "SKIPPED. Hidden/system file, always ignored")
        return
    if ext in s.incomplete_exts:
        line("Result:", f"SKIPPED. '{ext}' means an unfinished download")
        return
    if real and time.time() - real.stat().st_mtime < s["min_file_age_minutes"] * 60:
        line("Result:", f"SKIPPED for now. Changed in the last {s['min_file_age_minutes']} minutes")
        return

    reason = junk_reason(name, size, s)
    if reason:
        line("Result:", f"JUNK ({reason}) -> {s.junk_dir}")
        return
    if size is None and ext in s.video_exts and "sample" in name.lower():
        line("Junk check:", f"has 'sample' in the name: junk only if under {s['junk_sample_max_mb']} MB")

    if ext in s.subtitle_exts:
        _explain_matching(s, cache, name, "video", s.videos_lib, s.video_exts, True,
                          s["subtitle_review_threshold"], s["subtitle_match_threshold"], line)
        return
    if ext in s.lyrics_exts:
        _explain_matching(s, cache, name, "song", s.music, s.audio_exts, False,
                          s["lyrics_match_threshold"], None, line)
        return

    if ext in s.video_exts:
        result = series_for(Path(name).stem, parents)
        if result:
            show, season, source = result
            folder, _, _ = plan_series_folders([(Path(name), parents)], s)[Path(name)]
            line("Series:", f"YES. Show '{show}', " + (f"season {season}" if season is not None else "no season tag")
                 + f" (found in the {source})")
            if folder != show:
                line("", f"joins the existing similar folder '{folder}'")
            dest = series_destination(folder, season, s)
            line("Result:", f"{dest / name}")
            return
        line("Series:", "no (no episode/season tag in the name"
             + (", and none usable from the folder" if parents else "") + "), so it is treated as a movie/other video")

    dest = destination_for(name, size, newest, s)
    if ext in s.video_exts and size is None:
        line("Result:", f"{s.folders['Videos'] / name}  (or straight into {s.videos_lib} if over "
             f"{s.video_size_limit // 1024 // 1024} MB)")
    else:
        line("Result:", str(dest / name))
    for cat, (_, exts) in s.categories.items():
        pct = s["random_root_percent"].get(cat, 0)
        if ext in exts and pct:
            roll = stable_roll(name)
            line("Random mix:", f"roll {roll} of 100: {pct}% of {cat.lower()} go straight into the main folder "
                 f"(roll below {pct}), so this one goes " + ("there" if goes_to_root(cat, name, s) else f"to {s.category_dir[cat]}"))
    if ext in s.installer_exts and newest is None:
        line("Installer age:", f"moves to {s.old_installers_dir} instead if older than {s['old_installer_days']} days")
    line("Note:", "a duplicate check also runs when the file is really moved")


def _explain_matching(s, cache, name, noun, library, exts, check_episodes, strong, weak, line):
    stem = Path(name).stem
    base, tags = split_subtitle_name(stem, s) if check_episodes else (stem, "")
    if check_episodes:
        line("Language/tags:", tags or "none")
    candidates = cache.walk_files(library, exts)
    line("Candidates:", f"{len(candidates)} {noun} file(s) in {library}")
    ranked, skipped = rank_matches(base, candidates, check_episodes, top=3)
    if skipped:
        line("Episode rule:", f"{skipped} {noun}(s) excluded because they are a different episode")
    if not ranked:
        line("Result:", f"NO MATCH -> {s.videos_lib if check_episodes else s.folders['Audio']}")
        return
    for i, (cand, score) in enumerate(ranked, 1):
        line(f"Match #{i}:", f"{score:.2f}  {cand.name}")
    best, score = ranked[0]
    if score >= strong:
        line("Result:", f"RENAMED to {best.stem}{tags}{Path(name).suffix.lower()} in {best.parent}")
    elif weak is not None and score >= weak:
        line("Result:", f"NEEDS REVIEW -> {s.review_dir} (score is between {weak} and {strong})")
    else:
        line("Result:", f"NO MATCH (best score {score:.2f} is below {weak if weak is not None else strong})")
