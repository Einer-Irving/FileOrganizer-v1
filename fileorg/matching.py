"""Name matching for subtitles and lyrics."""
import re
from difflib import SequenceMatcher
from functools import lru_cache

JUNK = (r"\b(2160p|1080p|720p|480p|x264|x265|h264|h265|hevc|bluray|brrip|"
        r"webrip|web ?dl|hdtv|aac|ac3|dts|10bit|eng|english)\b")


@lru_cache(maxsize=None)
def normalize(name):
    """Lowercase and strip release junk so names compare fairly."""
    name = name.lower()
    name = re.sub(r"[\[\(].*?[\]\)]", " ", name)
    name = re.sub(r"[._\-]+", " ", name)
    name = re.sub(JUNK, " ", name)
    return re.sub(r"\s+", " ", name).strip()


def episode_key(name):
    """S01E02, 1x02 or ' - 05' style episode numbers, if present."""
    name = name.lower()
    m = re.search(r"s(\d{1,2})e(\d{1,3})", name) or re.search(r"\b(\d{1,2})x(\d{2,3})\b", name)
    if m:
        return (int(m.group(1)), int(m.group(2)))
    m = re.search(r"\s-\s(\d{1,3})(?:v\d)?(?:\s|\[|\(|\.|$)", name)
    if m:
        return (None, int(m.group(1)))
    return None


def split_subtitle_name(stem, s):
    """'Show.S01E01.en.forced' -> ('Show.S01E01', '.en.forced'): keeps language and flag tags."""
    known = s.lang_tags | s.flag_tags
    parts = stem.split(".")
    tags = []
    while len(parts) > 1 and parts[-1].lower() in known:
        tags.insert(0, parts.pop().lower())
    return ".".join(parts), "".join("." + t for t in tags)


def rank_matches(stem, candidates, check_episodes=True, top=None):
    """Candidates ranked best-first as (path, score), plus how many the episode rule excluded."""
    target = normalize(stem)
    target_key = episode_key(stem) if check_episodes else None
    sm = SequenceMatcher(None, autojunk=False)
    sm.set_seq2(target)
    ranked, skipped = [], 0
    for c in candidates:
        if target_key:
            c_key = episode_key(c.stem)
            if c_key and c_key != target_key:
                skipped += 1       # different episode: never a match
                continue
        sm.set_seq1(normalize(c.stem))
        if sm.real_quick_ratio() < 0.5 or sm.quick_ratio() < 0.5:
            continue
        ranked.append((c, sm.ratio()))
    ranked.sort(key=lambda x: x[1], reverse=True)
    return (ranked[:top] if top else ranked), skipped


def best_match(stem, candidates, check_episodes=True):
    """Best candidate and its score (the caller decides whether it is good enough)."""
    ranked, _ = rank_matches(stem, candidates, check_episodes, top=1)
    return ranked[0] if ranked else (None, 0.0)
