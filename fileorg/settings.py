"""Settings: defaults, loading, validation, and the paths/lists every other module uses."""
import copy
import difflib
import json
import os
import re
from pathlib import Path

APP_DIR = Path(__file__).resolve().parent.parent      # the folder that holds organizer.py
CONFIG_PATH = APP_DIR / "organizer_config.json"


class ConfigError(Exception):
    """The program can't continue because of a settings problem."""


# ---- the [User] placeholder: "C:/Users/[User]/Documents" works on anyone's computer
USER_NAME = Path.home().name


def expand_user_token(text):
    """'C:/Users/[User]/Pictures' -> 'C:/Users/<whoever is signed in>/Pictures'"""
    return re.sub(r"\[user\]", lambda m: USER_NAME, text, flags=re.IGNORECASE)


def to_path(text):
    return Path(expand_user_token(str(text))).expanduser()


def portable(path):
    """Show a path with the signed-in user's name replaced by [User], using forward slashes."""
    s = str(path).replace("\\", "/")
    home = str(Path.home()).replace("\\", "/")
    if s.lower() == home.lower() or s.lower().startswith(home.lower().rstrip("/") + "/"):
        return home.rsplit("/", 1)[0] + "/[User]" + s[len(home):]
    return s


FOLDER_KEYS = ["Images", "Videos", "Audio", "Documents", "Archives", "Scripts", "Executables", "Code",
               "Others", "Duplicates", "Junk", "Old Installers", "Needs Review"]
NESTED = ("paths", "extensions", "folders")        # blocks where a missing entry just takes its default
LEGACY = {"duplicate_action"}                      # old settings that were replaced; silently ignored

DEFAULTS = {
    "paths": {"downloads": None, "pictures": None, "videos": None, "music": None, "documents": None},

    "video_size_limit_mb": 300,
    "subtitle_match_threshold": 0.6,
    "subtitle_review_threshold": 0.75,
    "lyrics_match_threshold": 0.75,
    "show_match_threshold": 0.85,

    "min_file_age_minutes": 5,
    "incomplete_extensions": [".crdownload", ".part", ".partial", ".tmp", ".!qb", ".!ut",
                              ".download", ".opdownload", ".aria2", ".bc!"],

    "ignore_hidden_files": True,
    "ignored_file_names": ["desktop.ini", "thumbs.db", "ehthumbs.db", ".ds_store"],
    "ignored_name_patterns": ["~$*"],
    "remove_leftover_system_files": True,

    "scan_subfolders": True,
    "ignored_folders": [],
    "protected_markers": [".dll", ".sln", ".csproj", ".jar", ".git", "node_modules",
                          "package.json", "requirements.txt", "pom.xml"],

    "duplicate_mode": "move_both",       # "move_both", "move_new_only" or "leave"

    "junk_extensions": [".nfo", ".sfv", ".diz"],
    "junk_name_patterns": ["rarbg.txt", "rarbg_do_not_mirror.exe", "torrent downloaded from*.txt"],
    "junk_sample_max_mb": 30,

    "old_installer_days": 30,            # 0 = off
    "installer_extensions": [".exe", ".msi"],

    "review_folder_name": "Needs Review",

    "folders": {k: None for k in FOLDER_KEYS},     # None = use the default folder for that kind of file
    "random_root_percent": {"Images": 50},         # % of these files that go straight into the library folder

    "extensions": {
        "Images":      [".jpg", ".jpeg", ".png", ".webp", ".gif", ".bmp"],
        "Videos":      [".mp4", ".mov", ".avi", ".mkv"],
        "Audio":       [".mp3", ".wav", ".flac", ".m4a"],
        "Documents":   [".pdf", ".txt", ".docx", ".xlsx", ".pptx"],
        "Archives":    [".zip", ".rar", ".tar", ".gz"],
        "Scripts":     [".py", ".js", ".html", ".css"],
        "Executables": [".exe", ".msi", ".bat", ".sh"],
        "Code":        [".c", ".cpp", ".java", ".cs"],
    },
    "subtitle_extensions": [".srt", ".ass", ".ssa", ".vtt", ".sub", ".idx", ".sup", ".smi", ".sbv"],
    "lyrics_extensions": [".lrc"],
    "language_tags": ["en", "eng", "english", "af", "fr", "es", "pt", "de", "it", "nl", "ru",
                      "ja", "ko", "zh", "ar", "tr", "pl", "sv"],
    "subtitle_tags": ["forced", "sdh", "cc", "hi", "default", "commentary"],

    "use_cache": True,
    "keep_logs_days": 90,                # 0 = keep logs forever
    "notifications": True,
    "notify_when_nothing_happened": False,
}

# ---------------------------------------------------------------- validation

def _number(lo=None, hi=None, integer=False):
    def check(v):
        if isinstance(v, bool) or not isinstance(v, (int, float)):
            return "must be a number (no quotes around it)"
        if integer and v != int(v):
            return "must be a whole number"
        if lo is not None and v < lo:
            return f"must be at least {lo}"
        if hi is not None and v > hi:
            return f"must be at most {hi}"
        return None
    return check


def _boolean(v):
    return None if isinstance(v, bool) else "must be true or false (lowercase, no quotes)"


def _choice(*options):
    def check(v):
        return None if v in options else "must be one of: " + ", ".join(f'"{o}"' for o in options)
    return check


def _strings(v):
    if isinstance(v, list) and all(isinstance(i, str) for i in v):
        return None
    return 'must be a list of text values, like ["a", "b"]'


def _folder_name(v):
    if not isinstance(v, str) or not v.strip():
        return "must be a folder name in quotes"
    if any(c in v for c in '\\/:*?"<>|'):
        return "can't contain \\ / : * ? \" < > |"
    return None


RULES = {
    "video_size_limit_mb": _number(lo=1),
    "subtitle_match_threshold": _number(0, 1),
    "subtitle_review_threshold": _number(0, 1),
    "lyrics_match_threshold": _number(0, 1),
    "show_match_threshold": _number(0, 1),
    "min_file_age_minutes": _number(lo=0),
    "junk_sample_max_mb": _number(lo=0),
    "old_installer_days": _number(lo=0, integer=True),
    "keep_logs_days": _number(lo=0, integer=True),
    "ignore_hidden_files": _boolean,
    "remove_leftover_system_files": _boolean,
    "scan_subfolders": _boolean,
    "use_cache": _boolean,
    "notifications": _boolean,
    "notify_when_nothing_happened": _boolean,
    "duplicate_mode": _choice("move_both", "move_new_only", "leave"),
    "review_folder_name": _folder_name,
    "incomplete_extensions": _strings, "installer_extensions": _strings,
    "junk_extensions": _strings, "subtitle_extensions": _strings, "lyrics_extensions": _strings,
    "ignored_file_names": _strings, "ignored_name_patterns": _strings, "ignored_folders": _strings,
    "protected_markers": _strings, "junk_name_patterns": _strings,
    "language_tags": _strings, "subtitle_tags": _strings,
}

EXT_KEYS = ["incomplete_extensions", "installer_extensions", "junk_extensions",
            "subtitle_extensions", "lyrics_extensions"]
LOWER_KEYS = ["ignored_file_names", "language_tags", "subtitle_tags", "protected_markers"]


def _hint(key, options):
    close = difflib.get_close_matches(key, list(options), n=1)
    return f" (did you mean '{close[0]}'?)" if close else ""


def _inside_or_same(path, parent):
    a = os.path.normcase(os.path.abspath(path))
    b = os.path.normcase(os.path.abspath(parent)).rstrip(os.sep)
    return a == b or a.startswith(b + os.sep)


def _norm_ext(x):
    x = x.strip().lower()
    return x if x.startswith(".") else "." + x


def validate(user, problems):
    """Merge the user's settings over the defaults, reporting anything unusable in `problems`."""
    if not isinstance(user, dict):
        raise ConfigError("The settings file must contain one JSON object, starting with { and ending with }.")
    cfg = copy.deepcopy(DEFAULTS)

    for key, value in user.items():
        if key in LEGACY:
            continue
        if key not in DEFAULTS:
            problems.append(f"Unknown setting '{key}'{_hint(key, DEFAULTS)} - ignored.")
        elif key == "folders":
            if not isinstance(value, dict):
                problems.append("'folders' must be a { ... } block. Using the defaults.")
                continue
            for k, v in value.items():
                if k not in DEFAULTS["folders"]:
                    problems.append(f"Unknown setting 'folders.{k}'{_hint(k, DEFAULTS['folders'])} - ignored.")
                elif v is None or v == "":
                    cfg["folders"][k] = None
                elif not isinstance(v, str):
                    problems.append(f"'folders.{k}' must be null or a folder path in quotes. Using the default.")
                elif not to_path(v).is_absolute():
                    problems.append(f"'folders.{k}' must be a full path like \"D:/Photos\" (got {v!r}). Using the default.")
                else:
                    cfg["folders"][k] = v
        elif key == "random_root_percent":
            if not isinstance(value, dict):
                problems.append("'random_root_percent' must be a { ... } block like {\"Images\": 50}. Using the default.")
                continue
            cfg["random_root_percent"] = {}
            for cat, pct in value.items():
                err = _number(0, 100)(pct)
                if cat not in DEFAULTS["extensions"]:
                    problems.append(f"Unknown category 'random_root_percent.{cat}'{_hint(cat, DEFAULTS['extensions'])} - ignored.")
                elif err:
                    problems.append(f"'random_root_percent.{cat}' {err} (got {pct!r}). Ignored.")
                else:
                    cfg["random_root_percent"][cat] = pct
        elif key == "paths":
            if not isinstance(value, dict):
                problems.append("'paths' must be a { ... } block. Using the defaults.")
                continue
            for k, v in value.items():
                if k not in DEFAULTS["paths"]:
                    problems.append(f"Unknown setting 'paths.{k}'{_hint(k, DEFAULTS['paths'])} - ignored.")
                elif v is None:
                    cfg["paths"][k] = None
                elif not isinstance(v, str) or not v.strip():
                    problems.append(f"'paths.{k}' must be null or a folder path in quotes. Using the default.")
                elif not to_path(v).is_absolute():
                    problems.append(f"'paths.{k}' must be a full path like \"D:/Media\" (got {v!r}). Using the default.")
                else:
                    cfg["paths"][k] = v
        elif key == "extensions":
            if not isinstance(value, dict):
                problems.append("'extensions' must be a { ... } block. Using the defaults.")
                continue
            for cat, exts in value.items():
                if cat not in DEFAULTS["extensions"]:
                    problems.append(f"Unknown category 'extensions.{cat}'{_hint(cat, DEFAULTS['extensions'])} - ignored.")
                elif _strings(exts):
                    problems.append(f"'extensions.{cat}' {_strings(exts)}. Using the default.")
                else:
                    cfg["extensions"][cat] = exts
        else:
            err = RULES[key](value)
            if err:
                problems.append(f"'{key}' {err} (got {value!r}). Using the default {DEFAULTS[key]!r}.")
            else:
                cfg[key] = value

    downloads = to_path(cfg["paths"]["downloads"]) if cfg["paths"]["downloads"] else Path.home() / "Downloads"
    for block in ("folders", "paths"):
        for k, v in cfg[block].items():
            if v and not (block == "paths" and k == "downloads") and _inside_or_same(to_path(v), downloads):
                problems.append(f"'{block}.{k}' can't be your Downloads folder or inside it (its files would be "
                                f"picked up again on the next run). Using the default.")
                cfg[block][k] = None

    for key in EXT_KEYS:
        cfg[key] = [_norm_ext(x) for x in cfg[key]]
    cfg["extensions"] = {c: [_norm_ext(x) for x in v] for c, v in cfg["extensions"].items()}
    for key in LOWER_KEYS:
        cfg[key] = [x.strip().lower() for x in cfg[key]]

    if cfg["subtitle_review_threshold"] < cfg["subtitle_match_threshold"]:
        problems.append("'subtitle_review_threshold' is lower than 'subtitle_match_threshold'; "
                        "using the match value for both.")
        cfg["subtitle_review_threshold"] = cfg["subtitle_match_threshold"]
    return cfg


def _missing_keys(user):
    missing = [k for k in DEFAULTS if k not in user]
    for block in NESTED:
        if isinstance(user.get(block), dict):
            missing += [f"{block}.{k}" for k in DEFAULTS[block] if k not in user[block]]
    return missing


def _merged_for_writing(user):
    """The user's own values, plus any new options the file doesn't have yet."""
    out = {}
    for key, default in DEFAULTS.items():
        if key not in user:
            out[key] = copy.deepcopy(default)
        elif key in NESTED and isinstance(user[key], dict):
            out[key] = {k: user[key].get(k, copy.deepcopy(v)) for k, v in default.items()}
            out[key].update({k: v for k, v in user[key].items() if k not in default})
        else:
            out[key] = user[key]
    out.update({k: v for k, v in user.items() if k not in DEFAULTS and k not in LEGACY})
    return out


# ---------------------------------------------------------------- Settings object

class Settings:
    def __init__(self, sandbox_root=None):
        self.config_path = CONFIG_PATH
        self.app_dir = APP_DIR
        self.sandbox = sandbox_root is not None
        self.problems = []
        self.notes = []
        self.cfg = self._load()
        cfg = self.cfg

        home = Path.home()
        if self.sandbox:
            r = Path(sandbox_root)
            self.downloads, self.pictures, self.videos_lib = r / "Downloads", r / "Pictures", r / "Videos"
            self.music, self.documents = r / "Music", r / "Documents"
        else:
            def pick(key, default):
                v = cfg["paths"].get(key)
                return to_path(v) if v else default
            self.downloads = pick("downloads", home / "Downloads")
            self.pictures = pick("pictures", home / "Pictures")
            self.videos_lib = pick("videos", home / "Videos")
            self.music = pick("music", home / "Music")
            self.documents = pick("documents", home / "Documents")

        self.recent = self.documents / "Recent Files"
        self.log_dir = self.recent / "Organizer Logs"

        # Where each kind of file goes. A folder you chose in the settings wins; otherwise the default.
        # (The sandbox always uses its own default folders, never your real ones.)
        self.folder_defaults = {
            "Images": self.pictures / "Images", "Videos": self.videos_lib / "Videos",
            "Audio": self.music / "Audio", "Documents": self.recent / "Documents",
            "Archives": self.recent / "Archives", "Scripts": self.recent / "Scripts",
            "Executables": self.recent / "Executables", "Code": self.recent / "Code",
            "Others": self.recent / "Others", "Duplicates": self.recent / "Duplicates",
            "Junk": self.recent / "Junk", "Old Installers": self.recent / "Old Installers",
            "Needs Review": self.videos_lib / cfg["review_folder_name"],
        }
        self.folders = {
            k: (to_path(cfg["folders"][k]) if cfg["folders"].get(k) and not self.sandbox else d)
            for k, d in self.folder_defaults.items()}
        self.duplicates_dir = self.folders["Duplicates"]
        self.junk_dir = self.folders["Junk"]
        self.old_installers_dir = self.folders["Old Installers"]
        self.review_dir = self.folders["Needs Review"]
        self.review_name = self.review_dir.name
        # Folders inside the Videos library that are not TV shows
        self.reserved_video_folders = {"Videos"} | {p.name for p in self.folders.values() if p.parent == self.videos_lib}

        # The sandbox uses tiny fake files, so its "big video" limit is 1 MB
        self.video_size_limit = (1 if self.sandbox else cfg["video_size_limit_mb"]) * 1024 * 1024
        # Windows keeps a creation date, which is the true download time; other systems don't
        self.age_uses_creation = (os.name == "nt") and not self.sandbox

        ext = cfg["extensions"]
        self.video_exts = ext["Videos"]
        self.audio_exts = ext["Audio"]
        self.subtitle_exts = cfg["subtitle_extensions"]
        self.lyrics_exts = cfg["lyrics_extensions"]
        self.incomplete_exts = cfg["incomplete_extensions"]
        self.installer_exts = cfg["installer_extensions"]
        self.junk_exts = cfg["junk_extensions"]
        self.markers = set(cfg["protected_markers"])
        self.lang_tags = set(cfg["language_tags"])
        self.flag_tags = set(cfg["subtitle_tags"])
        self.ignored_names = set(cfg["ignored_file_names"])
        self.ignored_patterns = [p.lower() for p in cfg["ignored_name_patterns"]]

        self.categories = {
            "Images":      (self.pictures,   ext["Images"]),
            "Videos":      (self.videos_lib, ext["Videos"]),
            "Audio":       (self.music,      ext["Audio"]),
            "Documents":   (self.recent,     ext["Documents"]),
            "Archives":    (self.recent,     ext["Archives"]),
            "Scripts":     (self.recent,     ext["Scripts"]),
            "Executables": (self.recent,     ext["Executables"]),
            "Code":        (self.recent,     ext["Code"]),
        }
        self.category_dir = {cat: self.folders[cat] for cat in self.categories}

        # Folders that undo may never delete, even if the script created them
        self.protected = {home, self.downloads, self.videos_lib, self.pictures, self.music, self.documents}
        # The organizer's own files, which must never be swept up from Downloads
        self.own_paths = {(APP_DIR / n).resolve() for n in ("organizer.py", "fileorg", "sandbox")}
        self.own_paths.add(self.config_path.resolve())

    def __getitem__(self, key):
        return self.cfg[key]

    def _load(self):
        path = self.config_path
        if not path.exists():
            path.write_text(json.dumps(DEFAULTS, indent=4), encoding="utf-8")
            try:
                from . import restore
                restore.create_restore_point("Original settings", "named")
            except Exception:      # noqa: BLE001 - a restore point is a bonus, never a reason to stop
                pass
            self.notes.append(f"Created the settings file: {path}\n"
                              "Tip: run Settings.bat (or: python organizer.py --setup) to choose your folders in a window.")
            return copy.deepcopy(DEFAULTS)
        try:
            user = json.loads(path.read_text(encoding="utf-8-sig"))
        except json.JSONDecodeError as e:
            raise ConfigError(
                f"{path.name} has a typo on line {e.lineno}, column {e.colno}: {e.msg}.\n"
                f"Fix it (a missing comma or quote is the usual cause), or delete the file to get a fresh one.")
        except OSError as e:
            raise ConfigError(f"Can't read {path}: {e}")
        cfg = validate(user, self.problems)
        missing = _missing_keys(user)
        if missing:
            try:
                path.write_text(json.dumps(_merged_for_writing(user), indent=4), encoding="utf-8")
                self.notes.append(f"Added {len(missing)} new option(s) to {path.name}: " + ", ".join(missing[:8])
                                  + (" ..." if len(missing) > 8 else ""))
            except OSError:
                pass
        return cfg

    def check_folders(self):
        if not self.downloads.is_dir():
            raise ConfigError(f"The Downloads folder was not found: {self.downloads}\n"
                              f"Set \"paths\" -> \"downloads\" in {self.config_path.name} to the right folder.")


def save_user_settings(updates):
    """Used by the settings window: merge `updates` into the file, check them, keep a backup."""
    path = CONFIG_PATH
    try:
        raw = json.loads(path.read_text(encoding="utf-8-sig")) if path.exists() else {}
    except (OSError, ValueError) as e:
        raise ConfigError(f"The settings file can't be read ({e}). Fix it or delete it first.")
    before = []
    validate(_merged_for_writing(raw), before)
    merged = _merged_for_writing(raw)
    for key, value in updates.items():
        if key in NESTED and isinstance(value, dict):
            merged[key].update(value)
        else:
            merged[key] = value
    after = []
    validate(merged, after)
    new_problems = [p for p in after if p not in before]
    if new_problems:
        raise ConfigError("\n".join("- " + p for p in new_problems))
    if path.exists():
        try:
            from . import restore
            restore.create_restore_point("Before saving settings", "auto", skip_if_same=True)
        except Exception:      # noqa: BLE001
            pass
    path.write_text(json.dumps(merged, indent=4), encoding="utf-8")
