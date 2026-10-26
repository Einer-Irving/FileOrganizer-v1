"""A settings window for people who would rather click than edit a text file."""
from pathlib import Path

from . import restore
from .settings import ConfigError, Settings, portable, save_user_settings

LIBRARIES = [
    ("downloads", "Downloads", "The folder to tidy up. Everything in it gets sorted."),
    ("pictures", "Pictures", "Your pictures library."),
    ("videos", "Videos", "Your videos library. TV shows get their own folders in here."),
    ("music", "Music", "Your music library."),
    ("documents", "Documents", "Your documents library. A 'Recent Files' folder is made inside it."),
]
FILE_TYPES = [
    ("Images", "Pictures", "Photos and images (jpg, png, gif...)"),
    ("Videos", "Videos (movies, clips)", "Single videos that are not part of a TV show"),
    ("Audio", "Music", "Songs and recordings (mp3, flac, wav...)"),
    ("Documents", "Documents", "PDFs, Word, Excel, PowerPoint, text files"),
    ("Archives", "Archives", "zip, rar, tar, gz"),
    ("Scripts", "Scripts", "py, js, html, css"),
    ("Executables", "Programs and installers", "exe, msi, bat, sh"),
    ("Code", "Code files", "c, cpp, java, cs"),
    ("Others", "Everything else", "Any file type not listed above"),
    ("Duplicates", "Duplicates", "Copies of the same file are set aside here for you to check"),
    ("Junk", "Junk", "Torrent leftovers: .nfo files, sample clips..."),
    ("Old Installers", "Old installers", "Installers (exe, msi) older than the number of days you choose"),
    ("Needs Review", "Subtitles to check", "Subtitles the program was not sure about"),
]
DUPLICATE_CHOICES = [
    ("move_both", "Put both copies in the Duplicates folder so I can compare them (recommended)"),
    ("move_new_only", "Leave the old copy where it is and move only the new one to Duplicates"),
    ("leave", "Do nothing: leave the new copy in Downloads"),
]
USER_NOTE = "[User] always means whoever is signed in to the computer, so these settings also work on other PCs."


def run_setup():
    try:
        import tkinter as tk
        from tkinter import filedialog, messagebox, ttk
    except ImportError:
        print("The settings window needs 'tkinter', which comes with the normal Python installer from python.org.\n"
              "You can still edit organizer_config.json in Notepad instead.")
        return 1
    try:
        s = Settings()
    except ConfigError as e:
        print(f"Settings problem: {e}\n\nTip: python organizer.py --restore-points lists earlier settings you can go back to.")
        return 2
    try:
        root = tk.Tk()
    except tk.TclError as e:
        print(f"Could not open a window ({e}).")
        return 1
    SetupWindow(root, s, tk, ttk, filedialog, messagebox)
    root.mainloop()
    return 0


class SetupWindow:
    def __init__(self, root, s, tk, ttk, filedialog, messagebox):
        self.root, self.s = root, s
        self.tk, self.ttk, self.filedialog, self.messagebox = tk, ttk, filedialog, messagebox
        root.title("File Organizer - Settings")
        root.geometry("840x620")
        root.minsize(660, 440)
        self._build(0)

    # ---------------------------------------------------------------- layout
    def _build(self, tab_index=0):
        root, ttk, s = self.root, self.ttk, self.s
        self.path_vars, self.folder_vars = {}, {}
        self.tabs = ttk.Notebook(root)
        self.tabs.pack(fill="both", expand=True, padx=10, pady=(10, 0))
        t1, t2, t3, t4 = (ttk.Frame(self.tabs) for _ in range(4))
        self.tabs.add(t1, text="  1. Main folders  ")
        self.tabs.add(t2, text="  2. Where each file type goes  ")
        self.tabs.add(t3, text="  3. Options  ")
        self.tabs.add(t4, text="  4. Restore points  ")

        self._intro(t1, "These are the big folders on your computer. If you leave a box empty, the normal "
                        "folder is used. Press Browse to pick a different one.\n" + USER_NOTE)
        defaults = {key: Path.home() / label for key, label, _ in LIBRARIES}
        body = self._scrollable(t1)
        for key, label, hint in LIBRARIES:
            self._row(body, label, hint, self.path_vars, key, s.cfg["paths"].get(key), defaults[key])

        self._intro(t2, "Choose the exact folder each kind of file is put in. An empty box means the "
                        "default shown in grey. The folder is created for you if it doesn't exist.\n" + USER_NOTE)
        body = self._scrollable(t2)
        for key, label, hint in FILE_TYPES:
            self._row(body, label, hint, self.folder_vars, key, s.cfg["folders"].get(key), s.folder_defaults[key])

        self._options(t3)
        self._restore_tab(t4)

        bar = ttk.Frame(root)
        bar.pack(fill="x", padx=10, pady=10)
        ttk.Button(bar, text="Save", command=self.save).pack(side="right")
        ttk.Button(bar, text="Cancel", command=root.destroy).pack(side="right", padx=8)
        ttk.Label(bar, text="Changes apply the next time you run the organizer.").pack(side="left")
        self.tabs.select(tab_index)

    def _reload(self):
        """Throw the window contents away and rebuild them from the settings file (after a restore)."""
        index = self.tabs.index(self.tabs.select())
        for child in self.root.winfo_children():
            child.destroy()
        self.s = Settings()
        self._build(index)

    def _intro(self, parent, text):
        self.ttk.Label(parent, text=text, wraplength=760, justify="left").pack(anchor="w", padx=12, pady=(10, 4))

    def _scrollable(self, parent):
        tk, ttk = self.tk, self.ttk
        canvas = tk.Canvas(parent, highlightthickness=0)
        bar = ttk.Scrollbar(parent, orient="vertical", command=canvas.yview)
        inner = ttk.Frame(canvas)
        inner.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        win = canvas.create_window((0, 0), window=inner, anchor="nw")
        canvas.bind("<Configure>", lambda e: canvas.itemconfigure(win, width=e.width))
        canvas.configure(yscrollcommand=bar.set)
        canvas.pack(side="left", fill="both", expand=True, padx=(8, 0), pady=4)
        bar.pack(side="right", fill="y", pady=4)
        canvas.bind("<Enter>", lambda e: canvas.bind_all("<MouseWheel>", lambda ev: canvas.yview_scroll(-1 * (ev.delta // 120), "units")))
        canvas.bind("<Leave>", lambda e: canvas.unbind_all("<MouseWheel>"))
        inner.columnconfigure(1, weight=1)
        return inner

    def _row(self, parent, label, hint, store, key, current, default):
        tk, ttk = self.tk, self.ttk
        var = tk.StringVar(value=current or "")
        store[key] = var
        r = parent.grid_size()[1]
        ttk.Label(parent, text=label, font=("TkDefaultFont", 10, "bold")).grid(row=r, column=0, sticky="w", padx=(6, 10), pady=(10, 0))
        ttk.Entry(parent, textvariable=var).grid(row=r, column=1, sticky="ew", pady=(10, 0))
        ttk.Button(parent, text="Browse...", command=lambda: self._browse(var, default, label)).grid(row=r, column=2, padx=4, pady=(10, 0))
        ttk.Button(parent, text="Use default", command=lambda: var.set("")).grid(row=r, column=3, padx=(0, 6), pady=(10, 0))
        # the default is shown with [User] instead of this PC's user name, so the text is true on any computer
        ttk.Label(parent, text=f"{hint}    Default: {portable(default)}", foreground="#666666").grid(
            row=r + 1, column=1, columnspan=3, sticky="w")

    def _browse(self, var, default, label):
        start = var.get() or str(default)
        start = start.replace("[User]", Path.home().name)
        while start and not Path(start).exists() and Path(start) != Path(start).parent:
            start = str(Path(start).parent)
        chosen = self.filedialog.askdirectory(parent=self.root, initialdir=start or None, title=f"Choose a folder for: {label}")
        if chosen:
            var.set(portable(chosen))

    # ---------------------------------------------------------------- tab 3
    def _options(self, tab):
        tk, ttk, s = self.tk, self.ttk, self.s
        f = ttk.Frame(tab)
        f.pack(fill="both", expand=True, padx=14, pady=10)

        ttk.Label(f, text="Pictures: mix some into the main Pictures folder", font=("TkDefaultFont", 10, "bold")).pack(anchor="w")
        ttk.Label(f, text="This share of pictures goes straight into your Pictures folder. The rest go into the "
                          "pictures folder from tab 2. The split looks random, but a picture always lands in the same "
                          "place, so the preview matches what really happens.", wraplength=760, justify="left").pack(anchor="w", pady=(0, 4))
        self.pct = tk.IntVar(value=int(s["random_root_percent"].get("Images", 0)))
        row = ttk.Frame(f)
        row.pack(anchor="w", fill="x")
        tk.Scale(row, from_=0, to=100, resolution=5, orient="horizontal", variable=self.pct, length=360).pack(side="left")
        ttk.Label(row, text="% straight into Pictures   (0 = never mix, 100 = always)").pack(side="left", padx=8)

        ttk.Label(f, text="When two files are exactly the same", font=("TkDefaultFont", 10, "bold")).pack(anchor="w", pady=(18, 2))
        self.dup = tk.StringVar(value=s["duplicate_mode"])
        for value, text in DUPLICATE_CHOICES:
            ttk.Radiobutton(f, text=text, value=value, variable=self.dup).pack(anchor="w")

        ttk.Label(f, text="Old installers", font=("TkDefaultFont", 10, "bold")).pack(anchor="w", pady=(18, 2))
        row = ttk.Frame(f)
        row.pack(anchor="w")
        ttk.Label(row, text="Set aside installers (exe, msi) older than").pack(side="left")
        self.days = tk.IntVar(value=int(s["old_installer_days"]))
        ttk.Spinbox(row, from_=0, to=365, width=5, textvariable=self.days).pack(side="left", padx=6)
        ttk.Label(row, text="days   (0 = never)").pack(side="left")

        self.notify = tk.BooleanVar(value=bool(s["notifications"]))
        ttk.Checkbutton(f, text="Show a pop-up message when the organizer finishes", variable=self.notify).pack(anchor="w", pady=(18, 0))

    # ---------------------------------------------------------------- tab 4: restore points
    def _restore_tab(self, tab):
        tk, ttk = self.tk, self.ttk
        self._intro(tab, "A restore point is a saved copy of your settings, like a Windows restore point. "
                         "Pick one from the list and press Restore to go back to how things were. "
                         "When you press Save, your previous settings are kept here automatically, "
                         "and you can make your own restore points too.")
        frame = ttk.Frame(tab)
        frame.pack(fill="both", expand=True, padx=12, pady=4)
        self.tree = ttk.Treeview(frame, columns=("when", "kind", "name"), show="headings", selectmode="browse", height=9)
        for col, text, width in (("when", "Date and time", 160), ("kind", "Type", 90), ("name", "Name", 420)):
            self.tree.heading(col, text=text)
            self.tree.column(col, width=width, anchor="w")
        bar = ttk.Scrollbar(frame, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=bar.set)
        self.tree.pack(side="left", fill="both", expand=True)
        bar.pack(side="right", fill="y")

        buttons = ttk.Frame(tab)
        buttons.pack(fill="x", padx=12, pady=6)
        ttk.Button(buttons, text="Restore selected", command=self.restore_selected).pack(side="left")
        ttk.Button(buttons, text="Create restore point...", command=self.create_point).pack(side="left", padx=8)
        ttk.Button(buttons, text="Delete selected", command=self.delete_selected).pack(side="left")

        where = ttk.Frame(tab)
        where.pack(fill="x", padx=12, pady=(0, 8))
        self.where_text = tk.StringVar()
        ttk.Label(where, textvariable=self.where_text, foreground="#666666", wraplength=620, justify="left").pack(side="left")
        ttk.Button(where, text="Change folder...", command=self.change_folder).pack(side="right")
        self._fill_points()

    def _fill_points(self):
        self.points = restore.list_restore_points()
        self.tree.delete(*self.tree.get_children())
        for i, p in enumerate(self.points):
            self.tree.insert("", "end", iid=str(i), values=(p.when_text, p.kind_text, p.title))
        self.where_text.set(f"Restore points are kept in: {portable(restore.restore_dir())}")

    def _selected_point(self):
        sel = self.tree.selection()
        if not sel:
            self.messagebox.showinfo("Pick one first", "Click a restore point in the list first.", parent=self.root)
            return None
        return self.points[int(sel[0])]

    def restore_selected(self):
        point = self._selected_point()
        if not point:
            return
        if not self.messagebox.askyesno(
                "Go back to this restore point?",
                f"Restore your settings from {point.when_text}\n({point.title})?\n\n"
                "Your current settings are saved as a new restore point first, so you can undo this.", parent=self.root):
            return
        try:
            restore.restore(point)
        except ConfigError as e:
            self.messagebox.showerror("Could not restore", str(e), parent=self.root)
            return
        self._reload()
        self.tabs.select(3)
        self.messagebox.showinfo("Restored", "Your settings were restored. The window now shows them.", parent=self.root)

    def create_point(self):
        from tkinter import simpledialog
        name = simpledialog.askstring(
            "Create restore point",
            "Give this restore point a name, for example: Before holiday\n\n"
            "It saves your settings as they are on disk now (press Save first if you just changed something).",
            parent=self.root)
        if name is None:
            return
        try:
            restore.create_restore_point(name.strip() or "My restore point", "named")
        except ConfigError as e:
            self.messagebox.showerror("Could not save", str(e), parent=self.root)
            return
        self._fill_points()

    def delete_selected(self):
        point = self._selected_point()
        if not point:
            return
        if not self.messagebox.askyesno("Delete restore point?", f"Delete the restore point from {point.when_text} "
                                        f"({point.title})? This can't be undone.", parent=self.root):
            return
        try:
            restore.delete_restore_point(point)
        except ConfigError as e:
            self.messagebox.showerror("Could not delete", str(e), parent=self.root)
        self._fill_points()

    def change_folder(self):
        chosen = self.filedialog.askdirectory(parent=self.root, initialdir=str(restore.restore_dir()),
                                              title="Choose where restore points are kept")
        if not chosen:
            return
        try:
            copied = restore.set_restore_dir(chosen)
        except ConfigError as e:
            self.messagebox.showerror("Could not use that folder", str(e), parent=self.root)
            return
        self._fill_points()
        if copied:
            self.messagebox.showinfo("Moved", f"{copied} restore point(s) were copied to the new folder.", parent=self.root)

    # ---------------------------------------------------------------- saving
    def collect(self):
        def clean(v):
            text = v.get().strip()
            return portable(text) if text else None      # always stored with [User], so it works on any PC
        try:
            days = int(self.days.get())
        except (self.tk.TclError, ValueError):
            raise ConfigError("The number of days for old installers must be a whole number.")
        return {
            "paths": {k: clean(v) for k, v in self.path_vars.items()},
            "folders": {k: clean(v) for k, v in self.folder_vars.items()},
            "random_root_percent": {**self.s["random_root_percent"], "Images": int(self.pct.get())},
            "duplicate_mode": self.dup.get(),
            "old_installer_days": days,
            "notifications": bool(self.notify.get()),
        }

    def save(self):
        try:
            save_user_settings(self.collect())
        except ConfigError as e:
            self.messagebox.showerror("These settings can't be saved", f"Please fix this:\n\n{e}", parent=self.root)
            return
        self.messagebox.showinfo("Saved", "Your settings were saved.\nYour previous settings are kept as a restore point (tab 4).",
                                 parent=self.root)
        self.root.destroy()
