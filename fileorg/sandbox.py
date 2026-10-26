"""Sandbox: a fake Downloads/Videos/Music/... world made of tiny files, so you can test safely."""
import os
import shutil
import time
from pathlib import Path

MARKER = ".organizer_sandbox"
DAY = 86400


def sandbox_root(settings):
    return settings.app_dir / "sandbox"


def _make(root, rel, content, age_seconds=2 * DAY):
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    data = content if isinstance(content, bytes) else content.encode()
    path.write_bytes(data)
    t = time.time() - age_seconds
    os.utime(path, (t, t))


def reset_sandbox(root):
    """Delete the sandbox folder, but only if this program made it."""
    if root.exists():
        if not (root / MARKER).exists():
            raise RuntimeError(f"{root} exists but was not created by the organizer. Refusing to delete it.")
        shutil.rmtree(root)


def build_sandbox(root):
    """Create the fake folders and a spread of tricky files. Returns how many files were made."""
    root.mkdir(parents=True, exist_ok=True)
    (root / MARKER).write_text("Safe to delete. Created by the organizer's sandbox mode.\n")
    for lib in ("Downloads", "Pictures", "Videos", "Music", "Documents"):
        (root / lib).mkdir(exist_ok=True)
    d = "Downloads/"

    files = [
        # a series, a second season, a no-season episode, and a show with a similar name
        (d + "Black.Clover.S01E01.1080p.mkv", "bc-1"), (d + "Black.Clover.S01E02.1080p.mkv", "bc-2"),
        (d + "Black-Clover-S02E01.mkv", "bc-s2e1"), (d + "Black Clover - 05.mkv", "bc-5"),
        (d + "Attack.on.Titan.Part.2.-.05.mkv", "aot-p2"), (d + "Frieren 2nd Season - 01.mkv", "fr-2"),
        # movies: must NOT become series
        (d + "Dune.2021.mkv", "dune"), (d + "Harry.Potter.Deathly.Hallows.Part.2.mkv", "hp"),
        (d + "Big.Movie.2020.mkv", b"x" * (2 * 1024 * 1024)),           # over the sandbox's 1 MB video limit
        # subtitles: good match, tagged, wrong episode, uncertain
        (d + "Black.Clover.S01E01.en.srt", "sub1"), (d + "Black.Clover.S01E01.en.forced.srt", "sub1f"),
        (d + "Black Clover S01E02.srt", "sub2"), (d + "Black.Clover.S01E09.srt", "sub9"),
        (d + "Dune 2021 subs.srt", "dunesub"),
        # music + lyrics
        (d + "Artist - Song Title.mp3", "song"), (d + "Artist - Song Title.lrc", "lyrics"),
        # ordinary files, and an identical copy (duplicate)
        (d + "holiday.jpg", "jpg"), (d + "report.pdf", "report-body"), (d + "report (copy).pdf", "report-body"),
        (d + "notes.txt", "notes"), (d + "app.zip", "zip"), (d + "script.py", "print(1)"),
        # a dozen photos, to see the random split between Pictures/Images and the Pictures folder itself
        *[(d + f"photo_{i:02d}.jpg", f"photo-{i}") for i in range(1, 13)],
        # a duplicate of a file that is already filed (budget.pdf), to see BOTH copies set aside
        (d + "budget.pdf", "budget-body"),
        ("Documents/Recent Files/Documents/budget.pdf", "budget-body"),
        # installers: one old, one recent
        (d + "setup_old.exe", "old-installer"), (d + "setup_new.exe", "new-installer"),
        # junk, hidden and system files
        (d + "movie.sample.mp4", "sample"), (d + "info.nfo", "nfo"), (d + "RARBG.txt", "rarbg"),
        (d + "desktop.ini", "ini"), (d + ".hidden.txt", "hidden"),
        # a torrent folder: nameless episodes, subs in a Subs folder, junk and a system file
        (d + "Black Clover S3 1080p/01.mkv", "bc3-1"), (d + "Black Clover S3 1080p/02.mkv", "bc3-2"),
        (d + "Black Clover S3 1080p/Subs/01_English.srt", "bc3s1"),
        (d + "Black Clover S3 1080p/Subs/02_English.srt", "bc3s2"),
        (d + "Black Clover S3 1080p/RARBG.txt", "rarbg2"), (d + "Black Clover S3 1080p/Thumbs.db", "thumbs"),
        # a project folder (must be left alone)
        (d + "My Project/main.py", "print()"), (d + "My Project/lib.dll", "dll"),
        # already in the library from an earlier run (for --tidy)
        ("Videos/Black Clover/Black.Clover.S01E04.mkv", "bc-4"), ("Videos/Black Clover/Black Clover - 03.mkv", "bc-3"),
    ]
    for rel, content in files:
        age = 60 * DAY if rel.endswith("setup_old.exe") else 2 * DAY
        _make(root, rel, content, age)

    # things that look unfinished
    _make(root, d + "bigfile.mkv.crdownload", "partial")
    _make(root, d + "just_now.zip", "fresh", age_seconds=5)
    _make(root, d + "Still Downloading/episode.mkv.part", "partial")
    return len(files) + 3
