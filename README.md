# Parallax — Folder Compare

A lightweight, dual-pane folder comparison tool for macOS, Windows, and Linux.  
Single Python file — no dependencies beyond the standard library.

Inspired by [Beyond Compare](https://www.scootersoftware.com/) by Scooter Software.

---

## What it does

Parallax sits two folders side by side and shows you exactly what's different:

- **Same** — files that are identical on both sides
- **Different** — files that exist on both sides but differ (colour-coded by which side is newer)
- **Left Only / Right Only** — files that exist on one side only

Once you can see the differences, you can copy, move, or sync files between the two folders directly from the UI.

---

## Requirements

- Python 3.13 or later with `tkinter` support
  - **macOS**: download from [python.org](https://www.python.org/downloads/) — tkinter is included.
    Alternatively, use Homebrew: `brew install python-tk`
  - **Windows**: standard Python installer includes tkinter
  - **Linux**: install via your package manager, e.g. `sudo apt install python3-tk` (Debian/Ubuntu) or `sudo dnf install python3-tkinter` (Fedora) — **not tested**

---

## Running it

```bash
# Open the tool (it remembers your last folders)
python3 parallax.py

# Open with specific folders
python3 parallax.py /path/to/left /path/to/right

# macOS/Linux — via the launcher script
./run.sh /path/to/left /path/to/right
```

---

## Features

### Comparison
- Recursive folder tree comparison using MD5 hash + file size
- Colour-coded results: green (newer), pink (older), yellow (same age but different), orange (one side only)
- Folder sizes computed in the background — UI stays responsive during large scans
- Invisible placeholder rows keep both panels aligned row-for-row

### Navigation & display
- Clickable filter bar to show/hide Same / Different / Left Only / Right Only
- Column sorting by Name, Modified date, or Size (click header to toggle)
- Synchronized scrolling — both panels move together
- Go Up button (↑) to navigate both sides to their parent folder
- Double-click a file to open it in your default application

### File operations
- **Copy** — copy selected files to the other side
- **Move** — move selected files to the other side (deletes the source)
- **Update** — copy only the newer version of each differing file
- **Delete** — delete from one side or both, with confirmation
- **Rename** — rename a file on both sides at once
- Right-click context menu for all operations
- Set either panel to any subfolder as a new base folder

### Configuration
- Name filter system (include/exclude patterns) stored in `parallax.ini`
- Filter editor dialog (⚙ button) — edit patterns without restarting
- Remembers your last-used folder paths between sessions
- Each machine keeps its own `parallax.ini` — created automatically with default settings on first run

---

## Filter patterns

`parallax.ini` controls which files and folders are included or excluded from the scan.  
Pattern syntax follows Beyond Compare conventions:

| Pattern | Matches |
|---------|---------|
| `*.log` | Any file named `*.log` anywhere in the tree |
| `.../Logs` | Any folder named `Logs` at any depth |
| `./Cache` | Only the top-level `Cache` folder |
| `$RECYCLE.BIN` | Any entry with that exact name |

On first run, `parallax.ini` is created automatically with default settings. Edit it to suit your machine, or use the ⚙ Filters button inside the app.

---

## Project layout

```
parallax.py      ← the entire application (single file)
parallax.ini     ← your machine-specific filter config (created on first run, not committed to git)
run.sh           ← macOS/Linux launcher
```

---

## License

MIT License — free to use, modify, and distribute.
