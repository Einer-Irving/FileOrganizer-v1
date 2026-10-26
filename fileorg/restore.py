"""Settings restore points: saved copies of organizer_config.json that you can go back to."""
import json
import re
import shutil
from datetime import datetime
from pathlib import Path

from .settings import APP_DIR, CONFIG_PATH, ConfigError, portable, to_path

POINTER = APP_DIR / "restore_location.txt"          # remembers a folder you chose (kept outside the settings
DEFAULT_DIR = APP_DIR / "Settings Restore Points"   # file itself, so restoring can never lose track of it)
KEEP_AUTO = 20                                      # automatic points kept; ones you name are kept forever
NAME = re.compile(r"^(\d{4}-\d{2}-\d{2})_(\d{2}-\d{2}-\d{2}) \[(auto|named)\] ?(.*)\.json$")


class RestorePoint:
    def __init__(self, path, when, kind, label):
        self.path, self.when, self.kind, self.label = path, when, kind, label

    @property
    def when_text(self):
        return self.when.strftime("%d %b %Y, %H:%M")

    @property
    def kind_text(self):
        return "Named" if self.kind == "named" else "Automatic"

    @property
    def title(self):
        return self.label or "(no name)"


def restore_dir():
    try:
        text = POINTER.read_text(encoding="utf-8").strip()
    except OSError:
        text = ""
    if text:
        p = to_path(text)
        if p.is_absolute():
            return p
    return DEFAULT_DIR


def list_restore_points():
    """All restore points, newest first."""
    folder = restore_dir()
    points = []
    if folder.is_dir():
        for f in folder.glob("*.json"):
            m = NAME.match(f.name)
            if not m:
                continue
            try:
                when = datetime.strptime(f"{m.group(1)} {m.group(2)}", "%Y-%m-%d %H-%M-%S")
            except ValueError:
                continue
            points.append(RestorePoint(f, when, m.group(3), m.group(4)))
    return sorted(points, key=lambda p: p.when, reverse=True)


def _clean(label):
    return re.sub(r'[\\/:*?"<>|\[\]]', "", label).strip()[:60]


def create_restore_point(label="", kind="auto", skip_if_same=False):
    """Save a copy of the settings file as it is right now."""
    if not CONFIG_PATH.exists():
        raise ConfigError("There are no settings to save yet. Run the organizer once first.")
    try:
        data = CONFIG_PATH.read_bytes()
        existing = list_restore_points()
        if skip_if_same and existing and existing[0].path.read_bytes() == data:
            return existing[0]
        folder = restore_dir()
        folder.mkdir(parents=True, exist_ok=True)
        label = _clean(label)
        base = f"{datetime.now():%Y-%m-%d_%H-%M-%S} [{kind}]" + (f" {label}" if label else "")
        path, n = folder / f"{base}.json", 2
        while path.exists():
            path = folder / f"{base} ({n}).json"
            n += 1
        path.write_bytes(data)
    except OSError as e:
        raise ConfigError(f"The restore point could not be saved: {e}")
    if kind == "auto":
        for old in [p for p in list_restore_points() if p.kind == "auto"][KEEP_AUTO:]:
            try:
                old.path.unlink()
            except OSError:
                pass
    return next((p for p in list_restore_points() if p.path == path), None)


def restore(point):
    """Make a restore point the active settings. The current settings are saved as a new point first."""
    try:
        data = point.path.read_bytes()
        parsed = json.loads(data.decode("utf-8-sig"))
    except (OSError, ValueError) as e:
        raise ConfigError(f"That restore point can't be read ({e}).")
    if not isinstance(parsed, dict):
        raise ConfigError("That restore point is not a valid settings file.")
    if CONFIG_PATH.exists():
        create_restore_point(f"Before restoring {point.when:%d %b %Y %H-%M}", "auto")
    try:
        CONFIG_PATH.write_bytes(data)
    except OSError as e:
        raise ConfigError(f"The settings file could not be written: {e}")


def delete_restore_point(point):
    try:
        point.path.unlink()
    except OSError as e:
        raise ConfigError(f"Could not delete it: {e}")


def set_restore_dir(new):
    """Keep restore points in another folder. Existing ones are copied across. Returns how many."""
    new, old = Path(new), restore_dir()
    try:
        new.mkdir(parents=True, exist_ok=True)
        copied = 0
        if old.is_dir() and old.resolve() != new.resolve():
            for p in list_restore_points():
                if not (new / p.path.name).exists():
                    shutil.copy2(p.path, new / p.path.name)
                    copied += 1
        POINTER.write_text(portable(new), encoding="utf-8")
    except OSError as e:
        raise ConfigError(f"That folder can't be used: {e}")
    return copied
