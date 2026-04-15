# Parallax — Folder Compare: Project Context for Claude Code

## What this project is

A **single-file, tkinter-based** Python desktop app called **`parallax.py`** that mimics the Beyond Compare UI. No third-party packages are required — only the Python standard library.

**Location:**
```
/Users/gbrooks/Library/CloudStorage/OneDrive-GABTelTechnologiesInc/Python/Parallax/parallax.py
```

**Run it:**
```bash
python3 parallax.py [left_dir] [right_dir]
# or via the launcher:
./run.sh [left_dir] [right_dir]
```

---

## Rules — read these first

1. **Overwrite `parallax.py` directly** whenever you make changes — no approval needed.
2. **After every code change**, copy the file:
   ```bash
   cp parallax.py parallax.txt
   ```
   The user emails `parallax.txt` to share the script.
3. **After copying to `.txt`**, update this `CLAUDE.md` if any features, columns, behaviors, or key classes changed.
4. **Do not hardcode machine-specific exclude lists** inside `parallax.py`. Those belong only in `parallax.ini`.
5. Keep it a **single-file script** — no pip dependencies, no external modules.

---

## Features already implemented

### Comparison engine
- Recursively compares two folder trees using **MD5 hash + file size**
- Builds a `CompareNode` tree with status: `same` | `diff` | `left_only` | `right_only`
- Diff files track `newer_side`: `left` | `right` | `same`
- Diff files track `size_differs`: `True` when left and right file sizes differ
- Orphan files appear in **both panels** — the absent side gets an invisible placeholder row to keep row alignment

### UI layout
```
[ Path bar: Left entry  |  Right entry  |  ⟳ Compare button     ]
[ Toolbar: Copy ◄►  Move ←→(red)  Update ⇐⇒(green)  ⊕⊖↑↺⚙  ✕ ]
[ Filter bar: ■ Same  ■ Different  ■ Left Only  ■ Right Only    ]
[ Left panel tree  |  Right panel tree                          ]
[ Status bar: file counts                                       ]
```

### Treeview columns (per panel)
| Column   | Content |
|----------|---------|
| Name     | File/folder name with 📁 prefix for folders |
| Modified | Last-modified timestamp (`YYYY-MM-DD HH:MM`) |
| Size     | File size; diff files append `≠ sz` (sizes differ) or `≠ ct` (same size, content differs) |

### Color coding (dark theme, black background)
| Status                        | Color          |
|-------------------------------|----------------|
| Same                          | Dim white text |
| Different (newer side)        | Green          |
| Different (older side)        | Pink/red       |
| Different (equal/unknown age) | Yellow         |
| Left Only                     | Orange         |
| Right Only                    | Orange         |
| Absent-side placeholder       | Invisible (matches background) |
| Folders                       | Blue           |
| Orphan folders                | Orange         |

### Toolbar buttons (compact, icon-style with hover tooltips)
| Button | Color  | Action |
|--------|--------|--------|
| `◄ Copy` / `Copy ►` | Default | Copy selected to other side |
| `←` / `→` | **Red** | Move selected to other side (deletes source) |
| `⇐` / `⇒` | **Green** | Update — copies only the newer-version file |
| `⊕` `⊖` | Default | Expand / Collapse all folders |
| `↑` | Default | Go up to parent folder (both sides) |
| `↺` | Default | Re-run comparison |
| `⚙` | Default | Open name filter editor dialog |
| `✕` | Dark red | Exit |

### Other features
- **Filter bar** — clickable toggles to show/hide Same / Different / Left Only / Right Only rows
- **Right-click context menu** on either panel:
  - Set as Left/Right Base Folder (directories only — drills into that folder and re-compares)
  - Copy→, Move→, Rename…, Delete from Left/Right/Both
  - Reveal in Finder / Open in Explorer (single selection)
- **Enter key** on either path entry triggers the comparison (same as clicking Compare)
- **F5** re-runs the comparison (keyboard shortcut for ↺)
- **Double-click a file** opens it in the default app; directories expand/collapse natively
- **↑ Go Up button** — navigates both sides to their parent directory and re-compares
- **Column header sorting** — click Name, Modified, or Size to sort; click again to reverse; directories always float to top
- **Folder sizes** — directories show their recursive total size in the Size column, computed during comparison
- **Remember last paths** — left/right paths are saved to `parallax.ini` and restored at startup
- **Background comparison** — `build_tree()` runs in a `threading.Thread`; UI stays responsive during large scans
- **Status bar diff size** — shows total bytes to sync (e.g. `· 3.4 MB to sync`) alongside file counts
- **Synchronized scrolling** — both panels scroll together (MouseWheel, Button-4/5)
- **Hover tooltips** on every toolbar button
- **Resizable window** — `resizable(True, True)`
- **⚙ Filters dialog** — 4-panel editor (include/exclude files + folders) that saves to `parallax.ini`

### macOS button rendering
On macOS, `tk.Button` ignores `bg` due to native AppKit rendering. All buttons are created as `tk.Label` widgets on macOS (with `<Button-1>`, `<Enter>`, `<Leave>` bindings) so background colors work correctly. Windows/Linux use real `tk.Button`. The `_btn()` factory and `_update_btn_bg()` handle this automatically.

---

## Configuration files

All files live in the **same directory as `parallax.py`**:

| File | Purpose |
|------|---------|
| `parallax.ini` | Per-machine name filters — created automatically on first run |
| `parallax.txt` | Exact copy of `parallax.py` for emailing |
| `run.sh` | Launcher script (calls `python3 parallax.py`) |
| `CLAUDE.md` | This file |

### INI load order at startup
1. `parallax.ini` exists → read and use it
2. Not found → create `parallax.ini` from hardcoded `INI_DEFAULTS` with inline documentation comments

### Filter pattern syntax (matches Beyond Compare)
| Pattern | Type | Matches |
|---------|------|---------|
| `./Downloads/Postgresql` | Path | Only `Downloads/Postgresql` relative to root |
| `.../Logs` | Name | Any folder named `Logs` at any depth |
| `$RECYCLE.BIN` | Name | Any entry named `$RECYCLE.BIN` anywhere |
| `*.dropbox` | Name | Any file matching `*.dropbox` anywhere |

---

## Technical details

### Requirements
- **Python 3.13+** with `tkinter` — python.org installer includes it on macOS/Windows; Linux needs `python3-tk` via package manager
- VS Code workspace uses `.vscode/settings.json` to select the correct interpreter
- Platform detection at startup sets correct fonts and cursor names for macOS / Windows / Linux

### Machine-specific Python installs

| Machine | Python | Interpreter | tkinter |
|---------|--------|-------------|---------|
| **gbmacbook** | (primary dev machine — details TBD) | — | — |
| **gbmacmini** | Homebrew 3.14.3 (`python-tk@3.14` installed) | `/opt/homebrew/bin/python3` | ✓ working |
| Windows | system Python | `python` | — |

On **gbmacmini**: `python` is aliased to `python3`; older Intel builds (3.13) exist under `/usr/local/bin/` but are not the active interpreter.

### Key classes and functions
| Name | Purpose |
|------|---------|
| `CompareNode` | Data model for one file/folder in the comparison tree |
| `build_tree()` | Recursively builds the `CompareNode` tree, applying INI filters |
| `_classify_pattern()` | Parses a BC-style pattern into `('path', ...)` or `('name', ...)` |
| `_entry_excluded()` | Checks a name+rel_path against exclude patterns |
| `_entry_included()` | Checks a name+rel_path against include patterns |
| `_parse_ini_to_lists()` | Converts comma-separated INI strings to classified pattern dicts |
| `_ini_lists_to_raw()` | Converts parsed pattern dicts back to flat strings for the dialog |
| `FolderCompareApp` | Main `tk.Tk` subclass — UI, state, all event handlers |
| `_btn()` | Button factory — uses `tk.Label` on macOS, `tk.Button` elsewhere |
| `_update_btn_bg()` | Updates button bg color; keeps macOS label base color in sync |
| `_insert_nodes()` | Populates one treeview panel; inserts invisible placeholder rows for absent-side orphans |
| `_on_compare_done()` | Called via `self.after()` when background thread finishes; updates UI |
| `_sort_by()` / `_sort_nodes()` | Column-header sort (Name/Modified/Size); sorts tree recursively in-place |
| `_set_base_folder()` | Sets one side's root path and re-runs comparison |
| `_go_up()` | Navigates both sides to parent directory and re-compares |
| `_open_in_explorer()` | Reveals a path in Finder/Explorer/xdg-open |
| `_on_double_click()` | Opens files in default app on double-click |
| `_show_context_menu()` | Builds and displays right-click menu |
| `_sync_scroll()` | Keeps both panels scrolled to the same position |
| `_flatten()` | Instance method: flattens CompareNode tree to a list |
| `_flatten_nodes()` | Module-level helper: same as `_flatten()` but standalone |
| `load_ini()` | Reads `parallax.ini`; creates it from `INI_DEFAULTS` with comments if absent |
| `load_paths()` / `save_paths()` | Persist last-used left/right paths in `parallax.ini` |
| `_Tooltip` | Lightweight hover tooltip class |
| `COLORS` dict | All colour constants — edit here to retheme |

### Known issues / areas for improvement
- Right-click context menu may be unreliable on some macOS/Tk version combos (both `<Button-2>` and `<Button-3>` are bound as a workaround)
- The user compares a **Dropbox folder** against a **OneDrive folder** on macOS, and also runs the same script on **Windows** — each machine has its own `parallax.ini`

---

## Typical usage
```bash
# macOS
python3 parallax.py ~/Dropbox/Work/EDP/Axon ~/OneDrive/Python/EDP/Axon

# Windows (PowerShell)
python parallax.py "C:\Users\gbrooks\Dropbox\Work" "D:\Backup\Work"
```
