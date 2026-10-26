"""Rules that only need a file's name and size, so the real run and --explain agree."""
import fnmatch
import hashlib
import re
import time
from pathlib import Path


def file_age_ts(st, s):
    """Timestamp used to judge how old a file is."""
    return max(st.st_mtime, st.st_ctime) if s.age_uses_creation else st.st_mtime


def junk_reason(name, size, s):
    low, ext = name.lower(), Path(name).suffix.lower()
    if ext in s.junk_exts:
        return f"junk file type ({ext})"
    if any(fnmatch.fnmatch(low, p.lower()) for p in s["junk_name_patterns"]):
        return "known junk file name"
    if ext in s.video_exts and re.search(r"\bsample\b", re.sub(r"[._\-]+", " ", Path(name).stem.lower())):
        if size is not None and size < s["junk_sample_max_mb"] * 1024 * 1024:
            return "sample clip"
    return None


def is_old_installer(name, newest_ts, s, now=None):
    days = s["old_installer_days"]
    if not days or newest_ts is None or Path(name).suffix.lower() not in s.installer_exts:
        return False
    return (now or time.time()) - newest_ts > days * 86400


def stable_roll(name):
    """A number from 0 to 99 that looks random but is always the same for the same file name.

    That keeps the preview, the real run, a re-run and --explain in agreement about where a file goes."""
    return int(hashlib.sha256(name.lower().encode("utf-8")).hexdigest(), 16) % 100


def goes_to_root(cat, name, s):
    """True if this file is one of the 'mixed in' files that go straight into the library folder."""
    percent = s["random_root_percent"].get(cat, 0)
    return bool(percent) and stable_roll(name) < percent


def destination_for(name, size, newest_ts, s, now=None):
    """Folder a non-series file belongs in."""
    ext = Path(name).suffix.lower()
    if is_old_installer(name, newest_ts, s, now):
        return s.old_installers_dir
    for cat, (base, exts) in s.categories.items():
        if ext in exts:
            if cat == "Videos" and size is not None and size > s.video_size_limit:
                return base
            if goes_to_root(cat, name, s):
                return base
            return s.category_dir[cat]
    return s.folders["Others"]
