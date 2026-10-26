"""Disk helpers: hidden/system files, walking folders, unfinished downloads, project detection."""
import fnmatch
import os
import time
from pathlib import Path

WIN_HIDDEN, WIN_SYSTEM = 0x2, 0x4


def _attrs(path):
    try:
        return getattr(os.stat(path), "st_file_attributes", 0)     # only exists on Windows
    except OSError:
        return 0


def is_ignored_name(name, s):
    low = name.lower()
    if low in s.ignored_names or any(fnmatch.fnmatch(low, p) for p in s.ignored_patterns):
        return True
    return s["ignore_hidden_files"] and low.startswith(".")


def is_ignored(path, s):
    """Hidden files, Windows system files (desktop.ini, Thumbs.db...) and Office lock files."""
    if is_ignored_name(path.name, s):
        return True
    attrs = _attrs(path)
    return bool(attrs & WIN_SYSTEM) or (s["ignore_hidden_files"] and bool(attrs & WIN_HIDDEN))


def is_own(path, s):
    """The organizer's own files, or a folder that contains the organizer."""
    p = path.resolve()
    return p in s.own_paths or p == s.app_dir or p in s.app_dir.parents


def walk_files(root, s):
    """All non-ignored files under root, skipping hidden/system folders."""
    for dirpath, dirnames, filenames in os.walk(root):
        base = Path(dirpath)
        dirnames[:] = sorted(d for d in dirnames if not is_ignored(base / d, s))
        for n in sorted(filenames):
            p = base / n
            if not is_ignored(p, s):
                yield p


def is_busy(path, s):
    """Unfinished download: temp extension, or changed within the last few minutes."""
    try:
        if path.suffix.lower() in s.incomplete_exts:
            return True
        return time.time() - path.stat().st_mtime < s["min_file_age_minutes"] * 60
    except OSError:
        return True


def looks_like_project(folder, s):
    """An app or code project (contains .dll, .git, package.json...): never break it apart."""
    for _, dirnames, filenames in os.walk(folder):
        for n in dirnames + filenames:
            low = n.lower()
            if low in s.markers or Path(low).suffix in s.markers:
                return True
    return False


def folder_skip_reason(folder, s):
    if any(is_busy(f, s) for f in walk_files(folder, s)):
        return "still downloading"
    if looks_like_project(folder, s):
        return "looks like an app or project"
    return None
