"""Speed-ups: a folder-listing index (re-lists a folder only if it changed) and a file-hash cache."""
import hashlib
import json
import os
from pathlib import Path

MB = 1024 * 1024


class Cache:
    def __init__(self, settings, enabled=True):
        self.path = settings.log_dir / "cache.json"
        self.enabled = enabled
        self.dirs = {}        # folder -> {"m": modified time, "files": [...], "dirs": [...]}
        self.hashes = {}      # file -> [size, modified time, sha256]
        self.hits = self.misses = 0
        if enabled and self.path.exists():
            try:
                data = json.loads(self.path.read_text(encoding="utf-8"))
                self.dirs, self.hashes = data.get("dirs", {}), data.get("hashes", {})
            except (OSError, ValueError):
                pass

    # ---- folder index
    def list_dir(self, folder):
        key = str(folder)
        try:
            m = os.stat(folder).st_mtime_ns
        except OSError:
            return [], []
        entry = self.dirs.get(key)
        if self.enabled and entry and entry["m"] == m:
            self.hits += 1
            return entry["files"], entry["dirs"]
        files, dirs = [], []
        try:
            with os.scandir(folder) as it:
                for e in it:
                    (dirs if e.is_dir(follow_symlinks=False) else files).append(e.name)
        except OSError:
            return [], []
        self.misses += 1
        self.dirs[key] = {"m": m, "files": files, "dirs": dirs}
        return files, dirs

    def forget(self, folder):
        """Drop a folder from the index (called whenever we move files in or out of it)."""
        self.dirs.pop(str(folder), None)

    def walk_files(self, root, extensions):
        """Every file under `root` with one of the extensions."""
        root = Path(root)
        if not root.is_dir():
            return []
        out, stack = [], [root]
        while stack:
            d = stack.pop()
            files, dirs = self.list_dir(d)
            out.extend(d / n for n in files if Path(n).suffix.lower() in extensions)
            stack.extend(d / n for n in dirs)
        return sorted(out)

    # ---- hashing
    @staticmethod
    def quick_signature(path, size):
        """Hash of just the first and last megabyte: a cheap way to rule files out."""
        h = hashlib.sha256()
        with open(path, "rb") as f:
            h.update(f.read(MB))
            if size > 2 * MB:
                f.seek(-MB, os.SEEK_END)
                h.update(f.read(MB))
        return h.hexdigest()

    def full_hash(self, path):
        st = os.stat(path)
        key = str(path)
        entry = self.hashes.get(key)
        if self.enabled and entry and entry[0] == st.st_size and entry[1] == st.st_mtime_ns:
            return entry[2]
        h = hashlib.sha256()
        with open(path, "rb") as f:
            for chunk in iter(lambda: f.read(MB), b""):
                h.update(chunk)
        digest = h.hexdigest()
        self.hashes[key] = [st.st_size, st.st_mtime_ns, digest]
        return digest

    def save(self):
        if not self.enabled:
            return
        try:
            self.dirs = {k: v for k, v in self.dirs.items() if os.path.isdir(k)}
            self.hashes = {k: v for k, v in list(self.hashes.items())[-20000:] if os.path.exists(k)}
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps({"dirs": self.dirs, "hashes": self.hashes}), encoding="utf-8")
            tmp.replace(self.path)
        except OSError:
            pass
