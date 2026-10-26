FILE ORGANIZER  -  quick start
================================
EASIEST WAY (Windows): double-click one of these
  Settings.bat       choose your folders by clicking (no typing, no text files)
  Practice Run.bat   try everything on FAKE files first. Your real folders are never touched
  Organize Now.bat   tidy your Downloads. You see a preview and are asked before anything moves

Keep this whole folder together (organizer.py + the fileorg folder + the .bat files).

COMMAND LINE (optional)
  python organizer.py                  organize Downloads (preview, then asks y/N)
  python organizer.py --dry-run        preview only, nothing moves
  python organizer.py --yes            no question (for scheduled runs)
  python organizer.py --setup          open the settings window
  python organizer.py --restore-points         list saved settings you can go back to
  python organizer.py --restore-settings 2     go back to restore point number 2 (works even if the settings file is broken)
  python organizer.py --tidy           sort loose episodes in show folders into Season folders
  python organizer.py --undo           undo the last run   (--undo RUN_ID, --undo --only "text")
  python organizer.py --list           list runs
  python organizer.py --show           show everything the last run did
  python organizer.py --explain "Black Clover S2/01.mkv"   how would this file be handled?
  python organizer.py --explain "movie.mkv" --size 500     ...pretending it is 500 MB
  python organizer.py --sandbox        practice on fake files   (--sandbox-reset rebuilds them)
  python organizer.py --config         where the settings file is
  python organizer.py --help           everything else

Settings are saved in organizer_config.json next to organizer.py (created on first run).
The Settings window edits it for you. Tab 4 ("Restore points") works like a Windows restore point:
your previous settings are kept every time you press Save, you can make named ones, and you can go back to any of them.
Folder paths are stored as C:/Users/[User]/... where [User] means whoever is signed in, so the settings work on any PC.
If you have a file from an older version, copy it into this folder; new options are added automatically.
