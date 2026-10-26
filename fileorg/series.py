"""Series detection: show name and season from a file name, or from the folder it sits in."""
import re
from difflib import SequenceMatcher

from .matching import JUNK

# A file is only treated as a series if at least one of these is present.
# "Part 2" is deliberately NOT here (see PART_PATTERN) so movies sequels stay movies.
EPISODE_PATTERNS = [
    r"\bs\d{1,2}[ ._-]?e\d{1,3}\b",              # S01E02, S1E2
    r"\b\d{1,2}x\d{2,3}\b",                       # 1x02
    r"\b(?:season|episode|ep)[ ._-]?\d{1,3}\b",   # Season 1, Episode 5, Ep 5
    r"\bs\d{1,2}\b",                              # S01 on its own
    r"\s-\s\d{1,3}(?:v\d)?(?=\s|$|\.)",           # anime style: "Title - 05"
    r"\b\d{1,2}(?:st|nd|rd|th)[ ._-]?season\b",   # 2nd Season, 3rd Season
]
SEASON_PATTERNS = [
    r"\bs(\d{1,2})[ ._-]?e\d{1,3}\b",
    r"\b(\d{1,2})x\d{2,3}\b",
    r"\bseason[ ._-]?(\d{1,2})\b",
    r"\b(\d{1,2})(?:st|nd|rd|th)[ ._-]?season\b",
    r"\bs(\d{1,2})\b",
]
PART_PATTERN = r"\bpart[ ._-]?(\d{1,2})\b"      # only counts once a file is known to be a series
FOLDER_NOISE = r"\b(complete|collection|batch|uncut|dual audio|multi ?sub|bd|bdrip)\b"
BARE_EPISODE = re.compile(r"^(?:(?:e|ep|episode)[ ._-]?)?\d{1,3}(?:v\d)?$", re.I)      # "01", "E01"
LEADING_NUMBER = re.compile(r"^\d{1,3}(?:v\d)?[ ._-]+\S")                              # "01 - Title"


def _tidy(text):
    text = re.sub(r"[\[\(].*?[\]\)]", " ", text)     # drop [Group] and (2020)
    return re.sub(r"[._]+", " ", text)


def clean_title(text):
    """'black-clover' -> 'Black Clover'"""
    text = re.sub(JUNK, " ", text, flags=re.IGNORECASE)
    text = re.sub(r"[_\-]+", " ", text)
    text = re.sub(r"[^\w\s]", "", text)
    return " ".join(w[:1].upper() + w[1:] for w in text.split())


def find_season(text):
    for pat in SEASON_PATTERNS:
        m = re.search(pat, text, re.IGNORECASE)
        if m:
            return int(m.group(1))
    return None


def _tag_starts(text):
    starts = []
    for pat in EPISODE_PATTERNS:
        m = re.search(pat, text, re.IGNORECASE)
        if m:
            starts.append(m.start())
    return starts


def series_info(stem):
    """(show_name, season_or_None) if the file NAME alone says it's a series, else None."""
    s = _tidy(stem)
    starts = _tag_starts(s)
    if not starts:
        return None                   # no episode/season evidence: a movie or something else
    season = find_season(s)
    pm = re.search(PART_PATTERN, s, re.IGNORECASE)
    if pm:                            # series confirmed, so "Part N" may act as a season
        if season is None:
            season = int(pm.group(1))
        if pm.start() < min(starts):
            starts.append(pm.start())
    name = clean_title(s[:min(starts)])
    return (name, season) if name else None


def folder_title(name):
    """(title, season, looks_like_series_pack) for a folder name like 'Black Clover S2 [1080p]'."""
    s = _tidy(name)
    starts = _tag_starts(s)
    season = find_season(s)
    cut = min(starts) if starts else len(s)
    pm = re.search(PART_PATTERN, s, re.IGNORECASE)
    if pm and starts:
        if season is None:
            season = int(pm.group(1))
        cut = min(cut, pm.start())
    noise = re.search(FOLDER_NOISE, s[:cut], re.IGNORECASE)
    title = clean_title(re.sub(FOLDER_NOISE, " ", s[:cut], flags=re.IGNORECASE))
    return title, season, bool(starts or noise)


def episode_evidence(stem, folder_is_series_pack):
    s = _tidy(stem).strip()
    if _tag_starts(s) or BARE_EPISODE.match(s):
        return True
    return folder_is_series_pack and bool(LEADING_NUMBER.match(s))


def series_for(stem, parents=()):
    """(show, season, source) or None.

    The file's own name wins. Only when the name has no show title (e.g. '01.mkv', 'S01E05.mkv')
    AND still shows episode evidence, the folders it sits in (nearest first) supply the show name.
    A movie with no episode evidence stays a movie, whatever folder it is in.
    """
    own = series_info(stem)
    if own:
        return own[0], own[1], "file name"
    if not parents:
        return None
    folders = [folder_title(p) for p in parents]
    if not episode_evidence(stem, any(f[2] for f in folders)):
        return None
    season = find_season(_tidy(stem))
    show, source = None, None
    for pname, (title, fseason, _) in zip(parents, folders):
        if season is None and fseason is not None:
            season = fseason
        if show is None and title:
            show, source = title, pname
    if not show:
        return None
    return show, season, f"parent folder '{source}'"


def same_show(a, b, s):
    return SequenceMatcher(None, a.lower(), b.lower()).ratio() >= s["show_match_threshold"]


def show_folders(s):
    if not s.videos_lib.exists():
        return []
    return sorted(d for d in s.videos_lib.iterdir() if d.is_dir() and d.name not in s.reserved_video_folders)


def plan_series_folders(items, s):
    """items = [(path, parents)]. Returns {path: (folder, season, source)}; similar names share a folder."""
    info = {}
    for path, parents in items:
        r = series_for(path.stem, parents)
        if r:
            info[path] = r
    existing = [d.name for d in show_folders(s)]
    chosen, result = [], {}
    for path, (name, season, source) in sorted(info.items(), key=lambda kv: len(kv[1][0])):
        folder = next((c for c in existing + chosen if same_show(c, name, s)), None)
        if folder is None:
            folder = name
            chosen.append(name)
        result[path] = (folder, season, source)
    return result


def series_destination(folder, season, s):
    base = s.videos_lib / folder
    return base / f"Season {season}" if season is not None else base
