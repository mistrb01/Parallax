#!/usr/bin/env python3
"""
Parallax — Folder Compare
=========================
A dual-pane folder diff tool that runs on macOS, Windows, and Linux.
Built with Python's built-in tkinter library — no third-party packages required.

Features:
  - Side-by-side dual-pane tree view of two folders
  - Colour-coded status: Same, Different (older/newer), Left Only, Right Only
  - Recursive folder sizes computed in the background
  - Clickable filter buttons to show/hide each status category
  - Copy, Move, and smart Update (newer-wins) operations
  - Column sorting, Go Up navigation, Reveal in Finder/Explorer
  - Dim placeholder rows on the absent side keep rows aligned across both panels
  - Name-filter INI file (parallax.ini) with include/exclude patterns
  - Filter editor dialog (⚙ Filters button) to edit patterns without restarting

Usage:
    python3 parallax.py [left_dir] [right_dir]

Author: GABTel Technologies Inc.
"""

import os           # File and directory access
import sys          # Platform detection, command-line args
import shutil       # File copy / move operations
import hashlib      # MD5 hashing for byte-level file comparison
import fnmatch      # Shell-style wildcard pattern matching for name filters
import configparser # Read/write parallax.ini
import threading    # Background comparison thread (keeps UI responsive)
import subprocess   # Open files/folders in Finder/Explorer
import tkinter as tk
from tkinter import ttk, filedialog, messagebox, scrolledtext
from pathlib import Path        # (available for future use)
from datetime import datetime   # Formatting modification timestamps


# ════════════════════════════════════════════════════════════════════════════
# PLATFORM DETECTION
# Detect the OS once at startup so every widget can use the right font and
# cursor name without repeated if/else checks throughout the code.
#   sys.platform values:  'darwin' = macOS | 'win32' = Windows | 'linux'
# ════════════════════════════════════════════════════════════════════════════

_PLATFORM = sys.platform

if _PLATFORM == "darwin":
    FONT_MONO   = "Menlo"           # monospace font on macOS
    FONT_UI     = "Helvetica Neue"  # system UI font on macOS
    CURSOR_HAND = "pointinghand"    # macOS name for the hand cursor
elif _PLATFORM == "win32":
    FONT_MONO   = "Consolas"        # monospace font on Windows
    FONT_UI     = "Segoe UI"        # Windows system UI font
    CURSOR_HAND = "hand2"           # standard Tk cursor on Windows/Linux
else:                               # Linux and any other platform
    FONT_MONO   = "DejaVu Sans Mono"
    FONT_UI     = "Ubuntu"
    CURSOR_HAND = "hand2"


# ════════════════════════════════════════════════════════════════════════════
# INI FILE PATH  –  lives next to parallax.py
# ════════════════════════════════════════════════════════════════════════════

_SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
INI_PATH    = os.path.join(_SCRIPT_DIR, "parallax.ini")   # per-machine config

# Default filter values used on first run (include everything, exclude nothing).
INI_DEFAULTS = {
    "include_files":   "*",
    "exclude_files":   "",
    "include_folders": "*",
    "exclude_folders": "",
}


def load_ini() -> dict:
    """
    Load filter patterns for this machine.

    If parallax.ini exists, read and return it.
    Otherwise create it from INI_DEFAULTS (include everything, exclude nothing).
    """
    if os.path.exists(INI_PATH):
        cfg = configparser.ConfigParser()
        cfg.read(INI_PATH, encoding='utf-8')
        raw = {key: cfg.get("Filters", key, fallback=default)
               for key, default in INI_DEFAULTS.items()}
        return _parse_ini_to_lists(raw)

    # First run: create parallax.ini with defaults and inline documentation
    _write_ini(INI_DEFAULTS)
    return _parse_ini_to_lists(INI_DEFAULTS)


def save_ini(raw: dict):
    """Write filter patterns to parallax.ini, preserving any saved paths."""
    cfg = configparser.ConfigParser()
    cfg.read(INI_PATH, encoding='utf-8')
    paths = {
        "last_left":  cfg.get("Paths", "last_left",  fallback=""),
        "last_right": cfg.get("Paths", "last_right", fallback=""),
    }
    _write_ini(raw, paths=paths)


def load_paths() -> tuple:
    """Return (last_left, last_right) saved in parallax.ini, or ('','')."""
    if not os.path.exists(INI_PATH):
        return "", ""
    cfg = configparser.ConfigParser()
    cfg.read(INI_PATH, encoding='utf-8')
    return (cfg.get("Paths", "last_left",  fallback=""),
            cfg.get("Paths", "last_right", fallback=""))


def save_paths(left: str, right: str):
    """Persist the last-used folder paths to parallax.ini, preserving filters."""
    cfg = configparser.ConfigParser()
    cfg.read(INI_PATH, encoding='utf-8')
    raw = {key: cfg.get("Filters", key, fallback=default)
           for key, default in INI_DEFAULTS.items()}
    _write_ini(raw, paths={"last_left": left, "last_right": right})


def _write_ini(raw: dict, paths: dict = None):
    """
    Write parallax.ini with inline documentation comments.
    Optionally includes a [Paths] section when paths is provided.
    Comments are preserved on every write so the file stays human-readable.
    """
    sep = "# " + "\u2500" * 77
    lines = [
        "[Filters]",
        sep,
        "# Parallax \u2014 Folder Compare  \u2013  Name Filters",
        "# Edit patterns here, or use the \u2699 Filters button inside the app.",
        "#",
        "# Patterns use fnmatch wildcards:   *  matches anything",
        "#                                   ?  matches one character",
        "#                                   [abc]  matches a, b, or c",
        "#",
        "# Multiple patterns are comma-separated.",
        sep,
        "",
        "# Files to include  (* = all files)",
        f"include_files = {raw.get('include_files', '*')}",
        "",
        "# Files to exclude  (skipped even if they match include_files)",
        f"exclude_files = {raw.get('exclude_files', '')}",
        "",
        "# Folders to include  (* = all folders)",
        f"include_folders = {raw.get('include_folders', '*')}",
        "",
        "# Folders to exclude",
        f"exclude_folders = {raw.get('exclude_folders', '')}",
        "",
    ]
    if paths:
        lines += [
            "[Paths]",
            f"last_left = {paths.get('last_left', '')}",
            f"last_right = {paths.get('last_right', '')}",
            "",
        ]
    with open(INI_PATH, "w", encoding='utf-8') as f:
        f.write("\n".join(lines))


def _classify_pattern(p: str) -> tuple:
    """
    Classify one filter pattern the same way Beyond Compare does.

    Rules
    -----
    '.../name'   – .../  prefix means "bare name, match at any depth"
    './path'     – ./   prefix means "relative path from the scan root"
    '.\\path'    – .\\  prefix (Windows style) same as above
    'name'       – no path separator → bare name, match at any depth

    Returns
    -------
    ('path', normalized) – match against the full relative path from root
    ('name', normalized) – match against the bare filename / folder name
    """
    # Strip Beyond Compare's .../  (any-depth) prefix → bare name match
    if p.startswith("...") and len(p) > 3 and p[3] in ("/", "\\"):
        return ("name", p[4:])

    # Normalise backslashes to forward slashes
    p = p.replace("\\", "/")

    # Strip leading ./
    if p.startswith("./"):
        p = p[2:]

    # If a path separator remains, treat as relative-path pattern
    if "/" in p:
        return ("path", p)

    # Plain name (no separator)
    return ("name", p)


def _parse_ini_to_lists(raw: dict) -> dict:
    """
    Convert comma-separated INI strings to a classified pattern structure.

    Returns a dict where each key maps to:
        { 'name': [bare-name patterns],
          'path': [relative-path patterns] }

    Beyond Compare pattern semantics supported
    ------------------------------------------
    './Downloads/Postgresql'  → path pattern  (only that location)
    '.../Logs'                → name pattern  (any folder named Logs)
    '.dropbox'                → name pattern  (any entry named .dropbox)
    '$RECYCLE.BIN'            → name pattern  (anywhere)
    """
    result = {}
    for key, val in raw.items():
        name_pats, path_pats = [], []
        for token in val.split(","):
            p = token.strip()
            if not p:
                continue
            kind, normalized = _classify_pattern(p)
            if kind == "path":
                path_pats.append(normalized)
            else:
                name_pats.append(normalized)
        result[key] = {"name": name_pats, "path": path_pats}
    return result


def _ini_lists_to_raw(parsed: dict) -> dict:
    """
    Convert the parsed pattern structure back to flat comma-separated strings
    for display in the filter dialog text areas.
    Reconstructs the original strings by joining name + path patterns.
    """
    raw = {}
    for key, groups in parsed.items():
        if isinstance(groups, dict):
            all_pats = groups.get("name", []) + [
                "./" + p for p in groups.get("path", [])
            ]
        else:
            all_pats = groups   # fallback if already a flat list
        raw[key] = ", ".join(all_pats)
    return raw


def _entry_excluded(name: str, rel_path: str, patterns: dict) -> bool:
    """
    Return True if this file/folder should be excluded.

    name      : bare filename or folder name
    rel_path  : path relative to the scan root, using the OS separator
    patterns  : one element of the parsed filter dict  {'name': [...], 'path': [...]}
    """
    # Normalise rel_path to forward slashes for consistent matching
    rel = rel_path.replace(os.sep, "/")

    name_pats = patterns.get("name", []) if isinstance(patterns, dict) else patterns
    path_pats = patterns.get("path", []) if isinstance(patterns, dict) else []

    if any(fnmatch.fnmatch(name, p) for p in name_pats):
        return True
    if any(fnmatch.fnmatch(rel, p) for p in path_pats):
        return True
    return False


def _entry_included(name: str, rel_path: str, patterns: dict) -> bool:
    """
    Return True if this file/folder is covered by an include pattern.
    An empty include list is treated as "include everything".
    """
    name_pats = patterns.get("name", []) if isinstance(patterns, dict) else patterns
    path_pats = patterns.get("path", []) if isinstance(patterns, dict) else []

    if not name_pats and not path_pats:
        return True   # no include patterns → include everything

    rel = rel_path.replace(os.sep, "/")
    if any(fnmatch.fnmatch(name, p) for p in name_pats):
        return True
    if any(fnmatch.fnmatch(rel, p) for p in path_pats):
        return True
    return False


# ════════════════════════════════════════════════════════════════════════════
# COLOR PALETTE  (dark-mode, near-black background)
# ════════════════════════════════════════════════════════════════════════════

COLORS = {
    # ── Background layers (darkest → lightest) ────────────────────────────
    "bg":           "#000000",   # true-black window background
    "panel_bg":     "#050505",   # treeview panel background
    "header_bg":    "#111122",   # column headers, folder title bar
    "toolbar_bg":   "#0a0a0a",   # path bar, toolbar, filter bar
    "status_bg":    "#000000",   # status bar

    # ── Text colours ──────────────────────────────────────────────────────
    "text":         "#cdd6f4",   # primary text
    "subtext":      "#a6adc8",   # labels, status bar text
    "dir_fg":       "#89b4fa",   # folder names (blue)

    # ── File status colours ───────────────────────────────────────────────
    "same":         "#cdd6f4",   # same as primary text – identical files
    "diff":         "#f9e2af",   # yellow  – files differ, same/unknown age
    "diff_newer":   "#a6e3a1",   # green   – this side has the newer version
    "diff_older":   "#f38ba8",   # pink    – this side has the older version
    "left_only":    "#f5a742",   # orange  – orphan on left side
    "right_only":   "#f5a742",   # orange  – orphan on right side (same shade)
    "placeholder":  "#050505",   # same as panel_bg: completely invisible

    # ── Selection ─────────────────────────────────────────────────────────
    "selected_bg":  "#2a3a2a",   # row highlight when selected

    # ── Borders / separators ──────────────────────────────────────────────
    "border":       "#1a2a1a",   # sash between the two panes

    # ── Button colours ────────────────────────────────────────────────────
    "btn_bg":       "#0d0d0d",   # normal button background (near-black)
    "btn_hover":    "#2a2a2a",   # button background on hover
    "btn_fg":       "#f5c518",   # button label (golden yellow)
    "btn_active":   "#1a3d1a",   # filter button when its category is ON (dark green)

    # ── Dialog ────────────────────────────────────────────────────────────
    "dialog_bg":    "#0f0f17",   # filter dialog background

    # ── Error indicator ───────────────────────────────────────────────────
    "error":        "#f38ba8",
}


# ════════════════════════════════════════════════════════════════════════════
# UTILITY FUNCTIONS
# ════════════════════════════════════════════════════════════════════════════

def file_md5(path: str, chunk: int = 65536) -> str:
    """Return the MD5 hex-digest of a file, or '' on error."""
    h = hashlib.md5()
    try:
        with open(path, "rb") as f:
            while True:
                buf = f.read(chunk)
                if not buf:
                    break
                h.update(buf)
        return h.hexdigest()
    except (PermissionError, OSError):
        return ""


def fmt_size(n: int) -> str:
    """Convert bytes to a human-readable string: '1 KB', '2 MB', etc."""
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024:
            return f"{n:.0f} {unit}"
        n /= 1024
    return f"{n:.1f} TB"


def fmt_mtime(path: str) -> str:
    """Return last-modified timestamp as 'YYYY-MM-DD HH:MM', or '' on error."""
    try:
        t = os.path.getmtime(path)
        return datetime.fromtimestamp(t).strftime("%Y-%m-%d %H:%M")
    except OSError:
        return ""


def get_mtime(path: str) -> float:
    """Return last-modified timestamp as float, or 0.0 on error."""
    try:
        return os.path.getmtime(path)
    except OSError:
        return 0.0


def matches_any(name: str, patterns: list) -> bool:
    """Return True if name matches any of the fnmatch patterns in the list."""
    return any(fnmatch.fnmatch(name, p) for p in patterns)


# ════════════════════════════════════════════════════════════════════════════
# DATA MODEL  –  CompareNode  and  build_tree()
# ════════════════════════════════════════════════════════════════════════════

class CompareNode:
    """
    Represents a single file or directory in the comparison tree.

    Key attributes
    --------------
    status     : 'same' | 'diff' | 'left_only' | 'right_only'
    newer_side : 'left' | 'right' | 'same' | None  (diff files only)
    left_iid   : treeview item id in the LEFT panel
    right_iid  : treeview item id in the RIGHT panel
                 Keeping these separate fixed the bug where both panels
                 showed right-side data.
    """

    __slots__ = (
        "name", "rel_path", "is_dir",
        "left_exists", "right_exists",
        "left_path", "right_path",
        "status",       # 'same' | 'diff' | 'left_only' | 'right_only'
        "newer_side",   # which side is more recently modified (diff only)
        "size_differs", # True when left and right file sizes differ
        "left_size",    # total bytes on the left  (files: own size; dirs: recursive sum)
        "right_size",   # total bytes on the right (files: own size; dirs: recursive sum)
        "children",     # list[CompareNode] for directories
        "left_iid",     # treeview row id in the left panel
        "right_iid",    # treeview row id in the right panel
    )

    def __init__(self, name, rel_path, is_dir,
                 left_path=None, right_path=None):
        self.name         = name
        self.rel_path     = rel_path
        self.is_dir       = is_dir
        self.left_path    = left_path
        self.right_path   = right_path
        self.left_exists  = left_path  is not None and os.path.exists(left_path)
        self.right_exists = right_path is not None and os.path.exists(right_path)
        self.children     = []
        self.left_iid     = None
        self.right_iid    = None
        self.newer_side   = None
        self.size_differs = False
        self.left_size    = 0
        self.right_size   = 0
        self.status       = self._calc_status()

    def _calc_status(self) -> str:
        """Determine comparison status. Directories are rolled-up in build_tree."""
        if self.is_dir:
            if self.left_exists and not self.right_exists:  return "left_only"
            if self.right_exists and not self.left_exists:  return "right_only"
            return "same"

        # Cache individual file sizes (dirs get rolled-up in build_tree)
        try:
            if self.left_exists  and self.left_path:
                self.left_size  = os.path.getsize(self.left_path)
            if self.right_exists and self.right_path:
                self.right_size = os.path.getsize(self.right_path)
        except OSError:
            pass

        if self.left_exists and not self.right_exists:  return "left_only"
        if self.right_exists and not self.left_exists:  return "right_only"

        # Both exist — compare size then MD5
        try:
            ls, rs = self.left_size, self.right_size
            if ls == rs and file_md5(self.left_path) == file_md5(self.right_path):
                self.newer_side = "same"
                return "same"
            self.size_differs = (ls != rs)
            lt = get_mtime(self.left_path)
            rt = get_mtime(self.right_path)
            self.newer_side = "left" if lt > rt else ("right" if rt > lt else "same")
            return "diff"
        except OSError:
            return "diff"


def _flatten_nodes(nodes: list) -> list:
    """Flatten a CompareNode tree to a single list (files + dirs)."""
    result = []
    for n in nodes:
        result.append(n)
        if n.children:
            result.extend(_flatten_nodes(n.children))
    return result


def build_tree(left_root: str, right_root: str,
               rel: str = "", filters: dict = None) -> list:
    """
    Recursively build a CompareNode tree for a directory pair.

    Parameters
    ----------
    left_root  : absolute path of the left root folder
    right_root : absolute path of the right root folder
    rel        : current relative sub-path (empty for the root call)
    filters    : dict from load_ini() with include/exclude pattern lists.
                 If None, all files and folders are included.
    """
    if filters is None:
        filters = {k: ["*"] if "include" in k else []
                   for k in INI_DEFAULTS}

    left_dir  = os.path.join(left_root, rel)  if rel else left_root
    right_dir = os.path.join(right_root, rel) if rel else right_root

    # Union of names from both sides so orphans are caught
    names: set = set()
    if os.path.isdir(left_dir):
        names |= set(os.listdir(left_dir))
    if os.path.isdir(right_dir):
        names |= set(os.listdir(right_dir))

    nodes = []
    for name in sorted(names, key=lambda s: s.lower()):
        if name.startswith("."):
            continue    # always hide dot-files

        lp = os.path.join(left_dir,  name)
        rp = os.path.join(right_dir, name)
        is_dir = os.path.isdir(lp) or os.path.isdir(rp)

        # Build the relative path BEFORE filtering so path-patterns can match it
        child_rel = os.path.join(rel, name) if rel else name

        # ── Apply INI name filters ─────────────────────────────────────────
        # Each pattern is matched against the bare name OR the full relative
        # path from the scan root, depending on how it was written in the INI.
        #   'Postgresql'             → bare name, matches at any depth
        #   './Downloads/Postgresql' → rel-path, matches only that location
        if is_dir:
            inc = filters.get("include_folders", {"name": ["*"], "path": []})
            exc = filters.get("exclude_folders", {"name": [],    "path": []})
        else:
            inc = filters.get("include_files",   {"name": ["*"], "path": []})
            exc = filters.get("exclude_files",   {"name": [],    "path": []})

        if not _entry_included(name, child_rel, inc):
            continue
        if _entry_excluded(name, child_rel, exc):
            continue

        node = CompareNode(
            name=name,
            rel_path=child_rel,
            is_dir=is_dir,
            left_path=lp  if os.path.exists(lp) else None,
            right_path=rp if os.path.exists(rp) else None,
        )

        if is_dir:
            node.children = build_tree(left_root, right_root, child_rel, filters)
            # Roll-up: directory is 'diff' if any descendant differs
            if node.left_exists and node.right_exists:
                any_diff = any(
                    c.status in ("diff", "left_only", "right_only")
                    for c in node.children
                )
                node.status = "diff" if any_diff else "same"
            # Roll-up folder sizes from direct children (each child already summed its own)
            node.left_size  = sum(c.left_size  for c in node.children)
            node.right_size = sum(c.right_size for c in node.children)

        nodes.append(node)
    return nodes


# ════════════════════════════════════════════════════════════════════════════
# TOOLTIP HELPER
# ════════════════════════════════════════════════════════════════════════════

class _Tooltip:
    """Minimal hover tooltip that appears below any widget."""
    def __init__(self, widget, text: str):
        self._win = None
        widget.bind("<Enter>", lambda e: self._show(e, text), add="+")
        widget.bind("<Leave>", self._hide, add="+")
    def _show(self, event, text):
        x = event.widget.winfo_rootx()
        y = event.widget.winfo_rooty() + event.widget.winfo_height() + 4
        self._win = tk.Toplevel(event.widget)
        self._win.wm_overrideredirect(True)
        self._win.wm_geometry(f"+{x}+{y}")
        tk.Label(self._win, text=text, bg="#1a1a2e", fg="#e0e0e0",
                 relief="solid", bd=1, font=(FONT_UI, 10), padx=5, pady=3).pack()
    def _hide(self, _):
        if self._win:
            self._win.destroy()
            self._win = None


# ════════════════════════════════════════════════════════════════════════════
# MAIN APPLICATION
# ════════════════════════════════════════════════════════════════════════════

class FolderCompareApp(tk.Tk):

    def __init__(self, left_dir: str = "", right_dir: str = ""):
        super().__init__()

        # ── Window setup ──────────────────────────────────────────────────
        self.title("Parallax — Folder Compare")
        self.geometry("1280x800")
        self.configure(bg=COLORS["bg"])
        self.minsize(900, 500)
        self.resizable(True, True)

        # ── INI filters ───────────────────────────────────────────────────
        self._filters_parsed = load_ini()   # dict of lists
        self._filters_raw    = _ini_lists_to_raw(self._filters_parsed)  # dict of strs

        # ── Last-used paths (fall back to command-line args) ──────────────
        saved_left, saved_right = load_paths()
        if not left_dir:
            left_dir = saved_left
        if not right_dir:
            right_dir = saved_right

        # ── State variables ───────────────────────────────────────────────
        self.left_root  = tk.StringVar(value=left_dir)
        self.right_root = tk.StringVar(value=right_dir)

        # Separate iid→node maps per panel (fixes duplicate-data bug)
        self._left_nodes:  dict[str, CompareNode] = {}
        self._right_nodes: dict[str, CompareNode] = {}
        self._compare_nodes: list[CompareNode]    = []

        # Status filter toggles (all active by default)
        self._status_filters: set[str]             = {"same", "diff", "left_only", "right_only"}
        self._filter_btns:    dict[str, tk.Widget] = {}

        # Sort state — column key and direction
        self._sort_col: str  = ""      # "#0" | "modified" | "size" | ""
        self._sort_rev: bool = False

        # Background compare guard
        self._comparing: bool = False

        self._build_styles()
        self._build_ui()

        # F5 to refresh
        self.bind("<F5>", lambda _: self.run_compare())

        if left_dir or right_dir:
            self.after(100, self.run_compare)

    # ════════════════════════════════════════════════════════════════════════
    # TTK STYLES
    # ════════════════════════════════════════════════════════════════════════

    def _build_styles(self):
        style = ttk.Style(self)
        style.theme_use("clam")

        style.configure("Treeview",
                        background=COLORS["panel_bg"],
                        foreground=COLORS["text"],
                        fieldbackground=COLORS["panel_bg"],
                        borderwidth=0, rowheight=22,
                        font=(FONT_MONO, 12))
        style.configure("Treeview.Heading",
                        background=COLORS["header_bg"],
                        foreground=COLORS["text"],
                        borderwidth=0,
                        font=(FONT_MONO, 12, "bold"))
        style.map("Treeview",
                  background=[("selected", COLORS["selected_bg"])],
                  foreground=[("selected", COLORS["text"])])
        style.configure("TScrollbar",
                        background=COLORS["panel_bg"],
                        troughcolor=COLORS["bg"],
                        borderwidth=0)

    # ════════════════════════════════════════════════════════════════════════
    # BUTTON FACTORY
    # On macOS, highlightbackground must match bg to override AppKit styling.
    # ════════════════════════════════════════════════════════════════════════

    def _btn(self, parent, text: str, command,
             bg=None, fg=None, hover=None,
             size: int = 11, bold: bool = False,
             padx: int = 10, pady: int = 3) -> tk.Widget:
        """Create a consistently styled button.
        On macOS uses tk.Label (which respects bg); elsewhere uses tk.Button."""
        bg    = bg    or COLORS["btn_bg"]
        fg    = fg    or COLORS["btn_fg"]
        hover = hover or COLORS["btn_hover"]

        if _PLATFORM == "darwin":
            b = tk.Label(parent, text=text,
                         bg=bg, fg=fg,
                         relief="flat", bd=0,
                         padx=padx, pady=pady,
                         font=(FONT_UI, size, "bold" if bold else "normal"),
                         cursor=CURSOR_HAND)
            b._base_bg  = bg
            b._hover_bg = hover
            b.bind("<Button-1>", lambda _: command())
            b.bind("<Enter>",    lambda _: b.configure(bg=b._hover_bg))
            b.bind("<Leave>",    lambda _: b.configure(bg=b._base_bg))
        else:
            b = tk.Button(parent, text=text, command=command,
                          bg=bg, fg=fg,
                          activebackground=hover, activeforeground=fg,
                          relief="flat", bd=0,
                          padx=padx, pady=pady,
                          font=(FONT_UI, size, "bold" if bold else "normal"),
                          cursor=CURSOR_HAND)
        return b

    def _update_btn_bg(self, b: tk.Widget, bg: str):
        """Update button bg; on macOS also updates the label's stored base colour."""
        b.configure(bg=bg)
        if _PLATFORM == "darwin":
            b._base_bg = bg
        else:
            b.configure(highlightbackground=bg, highlightcolor=bg)

    # ════════════════════════════════════════════════════════════════════════
    # UI CONSTRUCTION
    # Layout:  Path bar → Toolbar → Filter bar → Dual pane → Status bar
    # ════════════════════════════════════════════════════════════════════════

    def _build_ui(self):

        # ── 1. Path bar ───────────────────────────────────────────────────
        path_frame = tk.Frame(self, bg=COLORS["toolbar_bg"], pady=6)
        path_frame.pack(fill="x")

        self._make_path_entry(path_frame, self.left_root,  "Left:",  "left")
        self._make_path_entry(path_frame, self.right_root, "Right:", "left")
        self._btn(path_frame, "⟳  Compare", self.run_compare,
                  size=12, bold=True, pady=4).pack(side="left", padx=(0, 12))

        # ── 2. Toolbar ────────────────────────────────────────────────────
        toolbar = tk.Frame(self, bg=COLORS["toolbar_bg"], pady=3)
        toolbar.pack(fill="x")
        tk.Frame(toolbar, bg=COLORS["toolbar_bg"], width=8).pack(side="left")

        def _sep():
            tk.Frame(toolbar, bg="#333", width=1).pack(
                side="left", fill="y", padx=5, pady=3)

        def _tb(label, cmd, tip, bg=None, fg=None, hover=None):
            b = self._btn(toolbar, label, cmd, bg=bg, fg=fg, hover=hover,
                          size=9, padx=6, pady=2)
            b.pack(side="left", padx=2)
            _Tooltip(b, tip)
            return b

        # Copy buttons (short text labels)
        _tb("◄ Copy", self.copy_right_to_left, "Copy selected  →  Left folder")
        _tb("Copy ►", self.copy_left_to_right, "Copy selected  →  Right folder")
        _sep()

        # Move buttons – RED, arrow-only
        _tb("←", self.move_right_to_left, "Move selected  →  Left (deletes source)",
            bg="#3a0808", fg="#e05050", hover="#5a1010")
        _tb("→", self.move_left_to_right, "Move selected  →  Right (deletes source)",
            bg="#3a0808", fg="#e05050", hover="#5a1010")
        _sep()

        # Update buttons – GREEN, arrow-only (newer-wins sync)
        _tb("⇐", self.update_left,  "Update Left  –  copy newer from Right",
            bg="#083a08", fg="#50e050", hover="#105a10")
        _tb("⇒", self.update_right, "Update Right  –  copy newer from Left",
            bg="#083a08", fg="#50e050", hover="#105a10")
        _sep()

        # Utility buttons (icon-only with tooltips)
        _tb("⊕", self.expand_all,         "Expand all folders")
        _tb("⊖", self.collapse_all,        "Collapse all folders")
        _tb("↑", self._go_up,             "Go up to parent folder (both sides)")
        _tb("↺", self.run_compare,         "Re-run comparison")
        _tb("⚙", self.open_filters_dialog, "Edit name filters")

        # Exit – right-aligned, dark red
        ex = self._btn(toolbar, "✕", self.destroy,
                       bg="#5a1a1a", hover="#7a2a2a", fg="#e05050",
                       size=11, bold=True, padx=8, pady=2)
        ex.pack(side="right", padx=(2, 10))
        _Tooltip(ex, "Exit")



        # ── 3. Status-filter bar ──────────────────────────────────────────
        # Clickable toggle buttons to show/hide each status category
        filter_frame = tk.Frame(self, bg=COLORS["toolbar_bg"], pady=4)
        filter_frame.pack(fill="x")

        tk.Label(filter_frame, text="Show:",
                 bg=COLORS["toolbar_bg"], fg=COLORS["subtext"],
                 font=(FONT_UI, 11)).pack(side="left", padx=(12, 4))

        filter_defs = [
            ("same",       "■ Same",       COLORS["same"]),
            ("diff",       "■ Different",  COLORS["diff"]),
            ("left_only",  "■ Left Only",  COLORS["left_only"]),
            ("right_only", "■ Right Only", COLORS["right_only"]),
        ]
        for key, label, color in filter_defs:
            if _PLATFORM == "darwin":
                b = tk.Label(filter_frame, text=label,
                             fg=color,
                             bg=COLORS["btn_active"],
                             relief="flat", bd=0,
                             padx=10, pady=2,
                             font=(FONT_UI, 11, "bold"),
                             cursor=CURSOR_HAND)
                b._base_bg  = COLORS["btn_active"]
                b._hover_bg = COLORS["btn_hover"]
                b.bind("<Button-1>", lambda _, k=key: self._toggle_status_filter(k))
                b.bind("<Enter>",    lambda _, w=b: w.configure(bg=w._hover_bg))
                b.bind("<Leave>",    lambda _, w=b: w.configure(bg=w._base_bg))
            else:
                b = tk.Button(filter_frame, text=label,
                              fg=color,
                              bg=COLORS["btn_active"],
                              activebackground=COLORS["btn_hover"],
                              activeforeground=color,
                              relief="flat", bd=0,
                              padx=10, pady=2,
                              font=(FONT_UI, 11, "bold"),
                              cursor=CURSOR_HAND,
                              command=lambda k=key: self._toggle_status_filter(k))
            b.pack(side="left", padx=4)
            self._filter_btns[key] = b

        # ── 4. Dual pane ──────────────────────────────────────────────────
        paned = tk.PanedWindow(self, orient="horizontal",
                               bg=COLORS["border"], sashwidth=4,
                               sashrelief="flat")
        paned.pack(fill="both", expand=True, pady=(2, 0))

        self.left_tree,  lf = self._make_tree_panel(paned, "Left Folder")
        self.right_tree, rf = self._make_tree_panel(paned, "Right Folder")
        paned.add(lf, stretch="always")
        paned.add(rf, stretch="always")

        # Scroll sync – both panels scroll together
        for tree in (self.left_tree, self.right_tree):
            tree.bind("<MouseWheel>", self._sync_scroll)  # Windows / macOS
            tree.bind("<Button-4>",   self._sync_scroll)  # Linux scroll up
            tree.bind("<Button-5>",   self._sync_scroll)  # Linux scroll down

        # Right-click context menu.
        # Bind Button-2 AND Button-3 to cover all macOS/Windows/Linux combos:
        #   macOS:   right-click fires Button-2 (older Tk) or Button-3 (newer Tk)
        #   Windows: right-click fires Button-3
        #   Linux:   right-click fires Button-3
        # We do NOT use menu.tk_popup on macOS because it can swallow the event;
        # _show_context_menu uses menu.post() which is more reliable.
        for tree, side in ((self.left_tree, "left"), (self.right_tree, "right")):
            tree.bind("<Button-2>",
                      lambda e, s=side: self._show_context_menu(e, s))
            tree.bind("<Button-3>",
                      lambda e, s=side: self._show_context_menu(e, s))
            tree.bind("<Double-1>",
                      lambda e, s=side: self._on_double_click(e, s))


        # ── 5. Status bar ──────────────────────────────────────────────────
        self.status_var = tk.StringVar(value="Select folders and click Compare.")
        tk.Label(self, textvariable=self.status_var,
                 bg=COLORS["status_bg"], fg=COLORS["subtext"],
                 anchor="w", padx=12,
                 font=(FONT_MONO, 11)).pack(fill="x", side="bottom", ipady=4)

    def _make_path_entry(self, parent, var: tk.StringVar,
                         label_text: str, side: str):
        frame = tk.Frame(parent, bg=COLORS["toolbar_bg"])
        frame.pack(side=side, expand=True, fill="x", padx=(12, 4))

        tk.Label(frame, text=label_text,
                 fg=COLORS["subtext"], bg=COLORS["toolbar_bg"],
                 font=(FONT_UI, 11)).pack(side="left")

        ent = tk.Entry(frame, textvariable=var,
                       bg=COLORS["header_bg"], fg=COLORS["text"],
                       insertbackground=COLORS["text"],
                       relief="flat", font=(FONT_MONO, 11),
                       width=40)
        ent.pack(side="left", fill="x", expand=True, padx=4, ipady=3)
        ent.bind("<Return>", lambda _: self.run_compare())

        self._btn(frame, "…", lambda v=var: self._browse(v),
                  size=12, padx=8, pady=2).pack(side="left")

    def _make_tree_panel(self, parent, title: str):
        """Build one pane: title label + Treeview + scrollbars."""
        frame = tk.Frame(parent, bg=COLORS["panel_bg"])

        tk.Label(frame, text=title,
                 bg=COLORS["header_bg"], fg=COLORS["dir_fg"],
                 font=(FONT_UI, 12, "bold"),
                 anchor="w", padx=10).pack(fill="x", ipady=4)

        tree_frame = tk.Frame(frame, bg=COLORS["panel_bg"])
        tree_frame.pack(fill="both", expand=True)

        cols = ("modified", "size")
        tree = ttk.Treeview(tree_frame, columns=cols,
                            show="tree headings", selectmode="extended")
        tree.heading("#0",       text="Name",     anchor="w",
                     command=lambda: self._sort_by("#0"))
        tree.heading("modified", text="Modified", anchor="w",
                     command=lambda: self._sort_by("modified"))
        tree.heading("size",     text="Size",     anchor="e",
                     command=lambda: self._sort_by("size"))
        tree.column("#0",       minwidth=160, width=300, anchor="w")
        tree.column("modified", minwidth=120, width=140, anchor="w")
        tree.column("size",     minwidth=80,  width=110, anchor="e")

        vsb = ttk.Scrollbar(tree_frame, orient="vertical",   command=tree.yview)
        hsb = ttk.Scrollbar(tree_frame, orient="horizontal", command=tree.xview)
        tree.configure(yscrollcommand=vsb.set, xscrollcommand=hsb.set)

        tree.grid(row=0, column=0, sticky="nsew")
        vsb.grid( row=0, column=1, sticky="ns")
        hsb.grid( row=1, column=0, sticky="ew")
        tree_frame.rowconfigure(0, weight=1)
        tree_frame.columnconfigure(0, weight=1)

        # Colour tags — ONE tag per row eliminates priority conflicts
        tree.tag_configure("same",        foreground=COLORS["same"])
        tree.tag_configure("diff",        foreground=COLORS["diff"])
        tree.tag_configure("diff_newer",  foreground=COLORS["diff_newer"])
        tree.tag_configure("diff_older",  foreground=COLORS["diff_older"])
        tree.tag_configure("left_only",   foreground=COLORS["left_only"])
        tree.tag_configure("right_only",  foreground=COLORS["right_only"])
        tree.tag_configure("dir",         foreground=COLORS["dir_fg"])
        tree.tag_configure("placeholder", foreground=COLORS["placeholder"])

        return tree, frame

    # ════════════════════════════════════════════════════════════════════════
    # BROWSE
    # ════════════════════════════════════════════════════════════════════════

    def _browse(self, var: tk.StringVar):
        d = filedialog.askdirectory(
            initialdir=var.get() or os.path.expanduser("~"))
        if d:
            var.set(d)

    # ════════════════════════════════════════════════════════════════════════
    # STATUS-FILTER TOGGLES  (Same / Different / Left Only / Right Only)
    # ════════════════════════════════════════════════════════════════════════

    def _toggle_status_filter(self, key: str):
        """Toggle a status category on/off and redraw both panels."""
        if key in self._status_filters:
            self._status_filters.discard(key)
            new_bg = COLORS["btn_bg"]       # black = inactive
        else:
            self._status_filters.add(key)
            new_bg = COLORS["btn_active"]   # dark green = active

        self._update_btn_bg(self._filter_btns[key], new_bg)

        if self._compare_nodes:
            self._populate_tree(self.left_tree,  self._compare_nodes, "left")
            self._populate_tree(self.right_tree, self._compare_nodes, "right")

    # ════════════════════════════════════════════════════════════════════════
    # NAME-FILTER DIALOG  (⚙ Filters button)
    # Mirrors the Beyond Compare "Name Filters" panel with 4 text areas.
    # Changes are saved to parallax.ini and the comparison is re-run.
    # ════════════════════════════════════════════════════════════════════════

    def open_filters_dialog(self):
        """Open the Name Filters editor dialog."""
        dlg = tk.Toplevel(self)
        dlg.title("Name Filters  –  parallax.ini")
        dlg.configure(bg=COLORS["dialog_bg"])
        dlg.geometry("700x520")
        dlg.resizable(True, True)
        dlg.transient(self)
        dlg.grab_set()

        # ── Instructions ─────────────────────────────────────────────────
        tk.Label(dlg,
                 text=("Patterns are comma-separated and use fnmatch wildcards  "
                       "(*  ?  [abc]).   Changes are saved to parallax.ini."),
                 bg=COLORS["dialog_bg"], fg=COLORS["subtext"],
                 font=(FONT_UI, 10), wraplength=680, justify="left",
                 anchor="w").pack(fill="x", padx=12, pady=(10, 4))

        # ── 2×2 grid of text areas ────────────────────────────────────────
        grid = tk.Frame(dlg, bg=COLORS["dialog_bg"])
        grid.pack(fill="both", expand=True, padx=12, pady=4)
        grid.columnconfigure(0, weight=1)
        grid.columnconfigure(1, weight=1)
        grid.rowconfigure(1, weight=1)
        grid.rowconfigure(3, weight=1)

        text_widgets: dict[str, tk.Text] = {}

        sections = [
            ("include_files",   "Include files:",   0, 0),
            ("exclude_files",   "Exclude files:",   0, 1),
            ("include_folders", "Include folders:", 2, 0),
            ("exclude_folders", "Exclude folders:", 2, 1),
        ]

        def _make_section(key, label, row, col):
            tk.Label(grid, text=label,
                     bg=COLORS["dialog_bg"], fg=COLORS["subtext"],
                     font=(FONT_UI, 11, "bold"),
                     anchor="w").grid(row=row, column=col,
                                      sticky="w", padx=(0 if col else 0, 6), pady=(6, 0))
            txt = tk.Text(grid, height=7, wrap="word",
                          bg=COLORS["panel_bg"], fg=COLORS["text"],
                          insertbackground=COLORS["text"],
                          relief="flat", font=(FONT_MONO, 11),
                          padx=6, pady=4)
            txt.grid(row=row+1, column=col, sticky="nsew",
                     padx=(0, 6 if col == 0 else 0), pady=(2, 4))
            # Pre-fill with current values
            txt.insert("1.0", self._filters_raw.get(key, ""))
            text_widgets[key] = txt

        for key, label, row, col in sections:
            _make_section(key, label, row, col)

        # ── Buttons ────────────────────────────────────────────────────────
        btn_frame = tk.Frame(dlg, bg=COLORS["dialog_bg"])
        btn_frame.pack(fill="x", padx=12, pady=(0, 10))

        def _reset():
            for key, default in INI_DEFAULTS.items():
                t = text_widgets[key]
                t.delete("1.0", "end")
                t.insert("1.0", default)

        def _save_and_apply():
            # Read values from text areas
            raw = {key: t.get("1.0", "end").strip()
                   for key, t in text_widgets.items()}
            save_ini(raw)
            self._filters_raw    = raw
            self._filters_parsed = _parse_ini_to_lists(raw)
            dlg.destroy()
            self.run_compare()  # re-run with new filters

        self._btn(btn_frame, "Reset to Defaults", _reset,
                  size=11).pack(side="left", padx=(0, 8))
        self._btn(btn_frame, "Cancel", dlg.destroy,
                  size=11).pack(side="right", padx=(8, 0))
        self._btn(btn_frame, "Save & Apply", _save_and_apply,
                  bg="#1a3d1a", hover="#2a5a2a",
                  size=11, bold=True).pack(side="right")

    # ════════════════════════════════════════════════════════════════════════
    # COMPARE
    # ════════════════════════════════════════════════════════════════════════

    def run_compare(self):
        """Validate paths then kick off a background comparison thread."""
        if self._comparing:
            return   # already running

        left  = self.left_root.get().strip()
        right = self.right_root.get().strip()

        if not left and not right:
            messagebox.showwarning("Missing Paths",
                                   "Please select at least one folder.")
            return
        if left and not os.path.isdir(left):
            messagebox.showerror("Not Found", f"Left path not found:\n{left}")
            return
        if right and not os.path.isdir(right):
            messagebox.showerror("Not Found", f"Right path not found:\n{right}")
            return

        self._comparing = True
        self.status_var.set("Comparing…")
        self.update_idletasks()

        left_root  = left  if left  else right
        right_root = right if right else left
        filters    = self._filters_parsed   # snapshot before thread starts

        def _worker():
            nodes = build_tree(left_root, right_root, filters=filters)
            self.after(0, lambda: self._on_compare_done(nodes, left, right))

        threading.Thread(target=_worker, daemon=True).start()

    def _on_compare_done(self, nodes: list, left: str, right: str):
        """Called on the main thread when the background compare finishes."""
        # Single-side override
        if not left:
            for n in self._flatten(nodes):
                n.status = "right_only"; n.left_exists = False; n.left_path = None
        elif not right:
            for n in self._flatten(nodes):
                n.status = "left_only"; n.right_exists = False; n.right_path = None

        self._compare_nodes = nodes
        self._left_nodes.clear()
        self._right_nodes.clear()

        self._populate_tree(self.left_tree,  nodes, "left")
        self._populate_tree(self.right_tree, nodes, "right")

        files = [n for n in self._flatten(nodes) if not n.is_dir]
        same  = sum(1 for n in files if n.status == "same")
        diff  = sum(1 for n in files if n.status == "diff")
        lo    = sum(1 for n in files if n.status == "left_only")
        ro    = sum(1 for n in files if n.status == "right_only")
        diff_bytes = sum(max(n.left_size, n.right_size)
                         for n in files if n.status in ("diff", "left_only", "right_only"))
        diff_sz = f"   ·   {fmt_size(diff_bytes)} to sync" if diff_bytes else ""

        self.status_var.set(
            f"Files: {len(files)}   Same: {same}   "
            f"Different: {diff}   Left Only: {lo}   Right Only: {ro}{diff_sz}"
        )

        save_paths(left, right)
        self._comparing = False

    def _flatten(self, nodes: list) -> list:
        result = []
        for n in nodes:
            result.append(n)
            if n.children:
                result.extend(self._flatten(n.children))
        return result

    def _populate_tree(self, tree: ttk.Treeview, nodes: list, side: str):
        tree.delete(*tree.get_children())
        self._insert_nodes(tree, nodes, side, parent="")

    def _insert_nodes(self, tree: ttk.Treeview,
                      nodes: list, side: str, parent: str):
        """
        Insert rows into one panel.

        Row alignment
        -------------
        Orphan files appear in BOTH panels. On the side where the file is
        ABSENT, a dim 'placeholder' row is inserted so that both panels have
        the same number of rows and files stay visually lined up.  The absent
        side shows the filename in dim grey with no size, date, or status label.

        Colour logic  (one tag per row — no priority conflicts)
        ------------
          placeholder  →  dim grey-purple  (absent side)
          orphan dir   →  orange           ('left_only' / 'right_only' tag)
          other dir    →  blue             ('dir' tag)
          diff_newer   →  green            (this panel has the newer copy)
          diff_older   →  pink             (this panel has the older copy)
          other        →  tag == status    (same, diff w/ equal age, etc.)
        """
        for node in nodes:

            # ── Status-filter: skip rows whose category is toggled off ─────
            # Applied to both panels including absent-side placeholder rows.
            if not node.is_dir and node.status not in self._status_filters:
                continue
            if node.is_dir and node.children:
                visible = [c for c in self._flatten(node.children)
                           if not c.is_dir and c.status in self._status_filters]
                if not visible:
                    continue

            # ── Is this the absent side? ──────────────────────────────────
            # left_only → exists only on left  → RIGHT panel gets placeholder
            # right_only → exists only on right → LEFT panel gets placeholder
            is_absent = (
                (node.status == "left_only"  and side == "right") or
                (node.status == "right_only" and side == "left")
            )

            # ── Metadata (modified / size) ────────────────────────────────
            # Placeholder rows have no metadata — the file isn't there.
            size_txt = mod_txt = ""
            if not is_absent:
                path   = node.left_path   if side == "left" else node.right_path
                exists = node.left_exists if side == "left" else node.right_exists
                if exists and path:
                    if node.is_dir:
                        # Show recursive folder size for this side
                        folder_sz = node.left_size if side == "left" else node.right_size
                        if folder_sz:
                            size_txt = fmt_size(folder_sz)
                    else:
                        try:
                            size_txt = fmt_size(os.path.getsize(path))
                            mod_txt  = fmt_mtime(path)
                        except OSError:
                            pass
                        # Suffix shows why the file is flagged as different:
                        #   ≠ sz  — file sizes differ between the two sides
                        #   ≠ ct  — same size but content differs (byte-level diff)
                        if node.status == "diff":
                            size_txt += "  ≠ sz" if node.size_differs else "  ≠ ct"

            # ── Colour tag  (exactly ONE tag per row) ─────────────────────
            if is_absent:
                # Dim placeholder: file not present on this side
                tags = ("placeholder",)

            elif node.is_dir:
                if node.status in ("left_only", "right_only"):
                    # Orphan directory → orange (no 'dir' tag so blue can't win)
                    tags = (node.status,)
                else:
                    # Non-orphan directory → blue
                    tags = ("dir",)

            elif node.status == "diff" and node.newer_side and node.newer_side != "same":
                # Diff file: green on the newer side, pink on the older side
                is_newer = (
                    (side == "left"  and node.newer_side == "left") or
                    (side == "right" and node.newer_side == "right")
                )
                tags = ("diff_newer",) if is_newer else ("diff_older",)

            else:
                # same, diffs with equal timestamps, and all other cases
                tags = (node.status,)

            # ── Insert row ────────────────────────────────────────────────
            prefix = "📁 " if node.is_dir else "   "
            iid = tree.insert(
                parent, "end",
                text=prefix + node.name,
                values=(mod_txt, size_txt),
                tags=tags,
                open=False,
            )

            # Store in the correct per-side map
            if side == "left":
                node.left_iid = iid
                self._left_nodes[iid] = node
            else:
                node.right_iid = iid
                self._right_nodes[iid] = node

            if node.children:
                self._insert_nodes(tree, node.children, side, parent=iid)

    # ════════════════════════════════════════════════════════════════════════
    # EXPAND / COLLAPSE
    # ════════════════════════════════════════════════════════════════════════

    # ════════════════════════════════════════════════════════════════════════
    # COLUMN SORT
    # ════════════════════════════════════════════════════════════════════════

    def _sort_by(self, col: str):
        """Toggle sort on col; re-populate both panels."""
        if self._sort_col == col:
            self._sort_rev = not self._sort_rev
        else:
            self._sort_col = col
            self._sort_rev = False
        self._sort_nodes(self._compare_nodes)
        self._populate_tree(self.left_tree,  self._compare_nodes, "left")
        self._populate_tree(self.right_tree, self._compare_nodes, "right")

    def _sort_key(self, node: CompareNode):
        # Dirs always float to the top regardless of sort column
        is_file = 0 if node.is_dir else 1
        if self._sort_col == "modified":
            path = node.left_path or node.right_path
            return (is_file, get_mtime(path) if path else 0.0)
        if self._sort_col == "size":
            return (is_file, max(node.left_size, node.right_size))
        return (is_file, node.name.lower())   # default: name

    def _sort_nodes(self, nodes: list):
        """Sort nodes in-place at every level of the tree."""
        nodes.sort(key=self._sort_key, reverse=self._sort_rev)
        for n in nodes:
            if n.children:
                self._sort_nodes(n.children)

    # ════════════════════════════════════════════════════════════════════════
    # GO UP / OPEN IN EXPLORER / DOUBLE-CLICK
    # ════════════════════════════════════════════════════════════════════════

    def _go_up(self):
        """Navigate both sides to their parent directory and re-compare."""
        for var in (self.left_root, self.right_root):
            p = var.get().strip()
            if p:
                parent = os.path.dirname(p)
                if parent != p:
                    var.set(parent)
        self.run_compare()

    def _open_in_explorer(self, path: str):
        """Reveal path in Finder (macOS), Explorer (Windows), or file manager (Linux)."""
        if _PLATFORM == "darwin":
            subprocess.run(["open", "-R", path])
        elif _PLATFORM == "win32":
            subprocess.run(["explorer", "/select,", path])
        else:
            subprocess.run(["xdg-open", os.path.dirname(path)])

    def _on_double_click(self, event, side: str):
        """Open a file in the default app; directories are handled by Treeview."""
        tree = self.left_tree if side == "left" else self.right_tree
        iid  = tree.identify_row(event.y)
        if not iid:
            return
        node_map = self._left_nodes if side == "left" else self._right_nodes
        node = node_map.get(iid)
        if not node or node.is_dir:
            return   # let Treeview expand/collapse directories natively
        path = node.left_path if side == "left" else node.right_path
        if not path or not os.path.exists(path):
            return
        if _PLATFORM == "darwin":
            subprocess.run(["open", path])
        elif _PLATFORM == "win32":
            os.startfile(path)
        else:
            subprocess.run(["xdg-open", path])

    def expand_all(self):
        for tree in (self.left_tree, self.right_tree):
            self._set_open(tree, "", True)

    def collapse_all(self):
        for tree in (self.left_tree, self.right_tree):
            self._set_open(tree, "", False)

    def _set_open(self, tree: ttk.Treeview, parent: str, state: bool):
        for iid in tree.get_children(parent):
            tree.item(iid, open=state)
            self._set_open(tree, iid, state)

    # ════════════════════════════════════════════════════════════════════════
    # SCROLL SYNC
    # ════════════════════════════════════════════════════════════════════════

    def _sync_scroll(self, event):
        other = self.right_tree if event.widget is self.left_tree else self.left_tree
        if   event.num == 4:  other.yview_scroll(-1, "units")
        elif event.num == 5:  other.yview_scroll( 1, "units")
        elif event.delta:     other.yview_scroll(int(-event.delta / 30), "units")

    # ════════════════════════════════════════════════════════════════════════
    # SELECTION HELPER
    # ════════════════════════════════════════════════════════════════════════

    def _selected_nodes(self, source_tree: ttk.Treeview) -> list:
        """Return CompareNodes for the currently selected rows in source_tree."""
        node_map = (self._left_nodes
                    if source_tree is self.left_tree
                    else self._right_nodes)
        return [node_map[iid]
                for iid in source_tree.selection()
                if iid in node_map]

    # ════════════════════════════════════════════════════════════════════════
    # RIGHT-CLICK CONTEXT MENU
    # ════════════════════════════════════════════════════════════════════════

    def _show_context_menu(self, event, side: str):
        """
        Build and display a context menu at the cursor position.

        If the user right-clicks on an unselected row it becomes selected
        first.  The menu is context-sensitive:
          - Copy / Move to the other side
          - Rename (single selection only)
          - Delete from this side / both sides
        """
        tree = self.left_tree if side == "left" else self.right_tree

        # Select the clicked row if it isn't already part of the selection
        iid = tree.identify_row(event.y)
        if iid and iid not in tree.selection():
            tree.selection_set(iid)

        nodes = self._selected_nodes(tree)
        if not nodes:
            return

        other = "right" if side == "left" else "left"
        n = len(nodes)
        label_n = f"{n} item(s)" if n > 1 else f"'{nodes[0].name}'"

        menu = tk.Menu(self, tearoff=0,
                       bg=COLORS["header_bg"], fg=COLORS["text"],
                       activebackground=COLORS["selected_bg"],
                       activeforeground=COLORS["text"],
                       relief="flat", bd=1,
                       font=(FONT_UI, 11))

        # ── Set as Base Folder (directories only, single selection) ──────
        if n == 1 and nodes[0].is_dir:
            dir_path = nodes[0].left_path if side == "left" else nodes[0].right_path
            if dir_path and os.path.isdir(dir_path):
                menu.add_command(
                    label=f"Set as {side.capitalize()} Base Folder",
                    command=lambda p=dir_path, s=side: self._set_base_folder(s, p))
                menu.add_command(
                    label=f"Set as {other.capitalize()} Base Folder",
                    command=lambda p=dir_path, s=other: self._set_base_folder(s, p))
                menu.add_separator()

        # ── Copy / Move ───────────────────────────────────────────────────
        menu.add_command(
            label=f"Copy {label_n}  →  {other.capitalize()}",
            command=lambda: self._copy_or_move(side, other, move=False))
        menu.add_command(
            label=f"Move {label_n}  →  {other.capitalize()}",
            command=lambda: self._copy_or_move(side, other, move=True))

        menu.add_separator()

        # ── Rename (single selection only) ────────────────────────────────
        if n == 1:
            menu.add_command(
                label=f"Rename  '{nodes[0].name}'…",
                command=lambda: self._rename_file(nodes[0]))
            menu.add_separator()

        # ── Delete ────────────────────────────────────────────────────────
        menu.add_command(
            label=f"Delete {label_n}  from  {side.capitalize()}",
            command=lambda: self._delete_files(nodes, side))
        menu.add_command(
            label=f"Delete {label_n}  from  Both Sides",
            command=lambda: self._delete_files(nodes, "both"))

        # ── Reveal in Finder / Explorer ───────────────────────────────────
        if n == 1:
            rev_path = nodes[0].left_path if side == "left" else nodes[0].right_path
            if rev_path and os.path.exists(rev_path):
                rev_label = "Reveal in Finder" if _PLATFORM == "darwin" else "Open in Explorer"
                menu.add_separator()
                menu.add_command(
                    label=rev_label,
                    command=lambda p=rev_path: self._open_in_explorer(p))

        try:
            menu.tk_popup(event.x_root, event.y_root)
        finally:
            menu.grab_release()

    def _rename_file(self, node: CompareNode):
        """
        Prompt for a new name and rename the file on every side where it exists.
        Works for files and folders.
        """
        import tkinter.simpledialog
        new_name = tkinter.simpledialog.askstring(
            "Rename",
            f"New name for '{node.name}':",
            initialvalue=node.name,
            parent=self)

        if not new_name or new_name.strip() == node.name:
            return

        new_name = new_name.strip()
        errors = []
        for path in (node.left_path, node.right_path):
            if path and os.path.exists(path):
                new_path = os.path.join(os.path.dirname(path), new_name)
                try:
                    os.rename(path, new_path)
                except Exception as e:
                    errors.append(str(e))

        if errors:
            messagebox.showerror("Rename Error", "\n".join(errors))
        self.run_compare()

    def _set_base_folder(self, side: str, path: str):
        """Set one side's root to path and re-run the comparison."""
        if side == "left":
            self.left_root.set(path)
        else:
            self.right_root.set(path)
        self.run_compare()

    def _delete_files(self, nodes: list, side: str):
        """
        Permanently delete selected items from 'left', 'right', or 'both' sides.
        Directories are removed recursively (shutil.rmtree).
        A confirmation dialog lists the paths before deleting.
        """
        to_delete = []
        for node in nodes:
            if side in ("left", "both") and node.left_path and os.path.exists(node.left_path):
                to_delete.append(node.left_path)
            if side in ("right", "both") and node.right_path and os.path.exists(node.right_path):
                to_delete.append(node.right_path)

        if not to_delete:
            return

        preview = "\n".join(to_delete[:10])
        if len(to_delete) > 10:
            preview += f"\n\u2026and {len(to_delete)-10} more"

        if not messagebox.askyesno(
                "Confirm Delete",
                f"Permanently delete {len(to_delete)} item(s)?\n\n{preview}",
                icon="warning"):
            return

        errors = []
        for path in to_delete:
            try:
                if os.path.isdir(path):
                    shutil.rmtree(path)   # recursive directory removal
                else:
                    os.remove(path)
            except Exception as e:
                errors.append(f"{path}: {e}")

        if errors:
            messagebox.showerror("Delete Error", "\n".join(errors[:8]))
        self.run_compare()


    def copy_left_to_right(self):    self._copy_or_move("left",  "right", move=False)
    def copy_right_to_left(self):   self._copy_or_move("right", "left",  move=False)
    def move_left_to_right(self):   self._copy_or_move("left",  "right", move=True)
    def move_right_to_left(self):   self._copy_or_move("right", "left",  move=True)
    def update_left(self):          self._update_side(src="right", dst="left")
    def update_right(self):         self._update_side(src="left",  dst="right")

    def _update_side(self, src: str, dst: str):
        """Copy all diff files where src_side is newer → dst_side."""
        candidates = [
            n for n in self._flatten(self._compare_nodes)
            if not n.is_dir and n.status == "diff" and n.newer_side == src
        ]
        if not candidates:
            messagebox.showinfo("Nothing to Update",
                                f"No files where {src.capitalize()} is newer.")
            return

        src_root = self.left_root.get() if src == "left" else self.right_root.get()
        dst_root = self.left_root.get() if dst == "left" else self.right_root.get()

        preview = "\n".join(n.rel_path for n in candidates[:10])
        if len(candidates) > 10:
            preview += f"\n…and {len(candidates)-10} more"

        if not messagebox.askyesno(
                f"Update {dst.capitalize()}",
                f"Overwrite {len(candidates)} file(s) in {dst.capitalize()} "
                f"with newer versions from {src.capitalize()}?\n\n{preview}"):
            return

        errors = []
        for node in candidates:
            src_path = node.left_path if src == "left" else node.right_path
            if not src_path or not os.path.exists(src_path):
                continue
            dst_path = os.path.join(dst_root, node.rel_path)
            try:
                os.makedirs(os.path.dirname(dst_path), exist_ok=True)
                shutil.copy2(src_path, dst_path)
            except Exception as e:
                errors.append(f"{node.rel_path}: {e}")

        if errors:
            messagebox.showerror("Errors",
                                 f"{len(errors)} error(s):\n" + "\n".join(errors[:8]))
        self.run_compare()

    def _copy_or_move(self, src_side: str, dst_side: str, move: bool):
        """Copy or move selected items from src_side to dst_side."""
        src_tree = self.left_tree if src_side == "left" else self.right_tree
        nodes    = self._selected_nodes(src_tree)

        if not nodes:
            messagebox.showinfo("No Selection", "Select one or more items first.")
            return

        src_root = self.left_root.get() if src_side == "left" else self.right_root.get()
        dst_root = self.left_root.get() if dst_side == "left" else self.right_root.get()
        op       = "Move" if move else "Copy"
        arrow    = "→" if src_side == "left" else "←"

        preview = "\n".join(n.rel_path for n in nodes[:10])
        if len(nodes) > 10:
            preview += f"\n…and {len(nodes)-10} more"

        if not messagebox.askyesno(
                f"Confirm {op}",
                f"{op} {len(nodes)} item(s) {arrow} {dst_side.capitalize()}?"
                f"\n\n{preview}"):
            return

        errors = []
        for node in nodes:
            src_path = node.left_path if src_side == "left" else node.right_path
            if not src_path or not os.path.exists(src_path):
                continue
            dst_path = os.path.join(dst_root, node.rel_path)
            try:
                os.makedirs(os.path.dirname(dst_path), exist_ok=True)
                if node.is_dir:
                    if move:
                        shutil.move(src_path, dst_path)
                    else:
                        shutil.copytree(src_path, dst_path, dirs_exist_ok=True)
                else:
                    (shutil.move if move else shutil.copy2)(src_path, dst_path)
            except Exception as e:
                errors.append(f"{node.rel_path}: {e}")

        if errors:
            messagebox.showerror("Errors",
                                 f"{len(errors)} error(s):\n" + "\n".join(errors[:8]))
        self.run_compare()


# ════════════════════════════════════════════════════════════════════════════
# ENTRY POINT
# ════════════════════════════════════════════════════════════════════════════

if __name__ == "__main__":
    # Strip trailing backslashes: on Windows, "C:\path\" passed in quotes
    # causes the backslash to escape the closing quote, merging arguments.
    left_arg  = sys.argv[1].rstrip("\\") if len(sys.argv) > 1 else ""
    right_arg = sys.argv[2].rstrip("\\") if len(sys.argv) > 2 else ""
    app = FolderCompareApp(left_dir=left_arg, right_dir=right_arg)
    app.mainloop()
