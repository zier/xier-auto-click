#!/usr/bin/env python3
"""
Xier-Auto-Click  v1.3.0

Two independent features:
  1. Quest Button Monitor — image-diff: clicks the quest button when its
     animation stops (inactive state).
  2. Auto-Click Scanner  — template matching: scans the full screen for
     saved button images and clicks them on sight.

All settings and the quest region are persisted to quest_btn_config.json.
Button templates are saved in btn_templates/.

Controls: F9 = Start all  |  F10 = Stop all
"""

import ctypes
try:
    ctypes.windll.shcore.SetProcessDpiAwareness(2)
except Exception:
    try:
        ctypes.windll.user32.SetProcessDPIAware()
    except Exception:
        pass

import sys
import os
import json
import time
import threading

import cv2
import numpy as np
import mss
import keyboard
import pydirectinput
import tkinter as tk
from tkinter import messagebox, simpledialog
from PIL import Image, ImageTk

_BASE_DIR = (os.path.dirname(sys.executable)
             if getattr(sys, "frozen", False)
             else os.path.dirname(os.path.abspath(__file__)))

pydirectinput.PAUSE = 0

CONFIG_FILE  = os.path.join(_BASE_DIR, "quest_btn_config.json")
TEMPLATE_DIR = os.path.join(_BASE_DIR, "btn_templates")

# ── Default values ─────────────────────────────────────────────────────────────
DEFAULTS = {
    "rounds":        3,
    "round_delay":   1.5,
    "diff_thresh":   5.0,
    "cycle_pause":   2.0,
    "match_thresh":  0.80,
    "scan_interval": 2.0,
    "click_cooldown":3.0,
}

# ── Dark theme ─────────────────────────────────────────────────────────────────
BG       = "#1e1e2e"
BG2      = "#2a2a3e"
BG3      = "#313145"
ACCENT   = "#7c6af7"
GREEN    = "#50fa7b"
RED_C    = "#ff5555"
YELLOW_C = "#f1fa8c"
GRAY     = "#6272a4"
WHITE    = "#f8f8f2"
FONT     = ("Segoe UI", 10)
FONT_B   = ("Segoe UI", 10, "bold")
FONT_S   = ("Segoe UI", 9)
FONT_T   = ("Consolas", 9)


# ── Config I/O ─────────────────────────────────────────────────────────────────
def load_config() -> dict:
    if os.path.exists(CONFIG_FILE):
        try:
            with open(CONFIG_FILE, encoding="utf-8") as f:
                data = json.load(f)
            cfg = dict(DEFAULTS)
            cfg.update({k: data[k] for k in DEFAULTS if k in data})
            region_keys = ("left", "top", "width", "height")
            if all(k in data for k in region_keys):
                cfg["quest_region"] = {k: data[k] for k in region_keys}
            return cfg
        except Exception:
            pass
    return dict(DEFAULTS)


def save_config(cfg: dict):
    data = {k: cfg[k] for k in DEFAULTS}
    if cfg.get("quest_region"):
        data.update(cfg["quest_region"])
    with open(CONFIG_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)


# ── Template store ─────────────────────────────────────────────────────────────
os.makedirs(TEMPLATE_DIR, exist_ok=True)
_INDEX_FILE = os.path.join(TEMPLATE_DIR, "index.json")


def _load_index() -> list[dict]:
    if os.path.exists(_INDEX_FILE):
        try:
            with open(_INDEX_FILE, encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass
    return []


def _save_index(entries: list[dict]):
    with open(_INDEX_FILE, "w", encoding="utf-8") as f:
        json.dump(entries, f, indent=2, ensure_ascii=False)


def load_templates() -> list[dict]:
    result = []
    for entry in _load_index():
        path = entry.get("path", "")
        if os.path.exists(path):
            img = cv2.imread(path, cv2.IMREAD_GRAYSCALE)
            if img is not None:
                result.append({**entry, "img_gray": img})
    return result


def save_template(name: str, img_bgr: np.ndarray) -> dict:
    entries = _load_index()
    tid = max((e["id"] for e in entries), default=0) + 1
    filename = f"template_{tid:03d}.png"
    path = os.path.join(TEMPLATE_DIR, filename)
    cv2.imwrite(path, img_bgr)
    entry = {"id": tid, "name": name, "path": path}
    entries.append(entry)
    _save_index(entries)
    return entry


def delete_template(tid: int):
    entries = _load_index()
    for e in entries:
        if e["id"] == tid:
            if os.path.exists(e["path"]):
                os.remove(e["path"])
            break
    _save_index([e for e in entries if e["id"] != tid])


# ── Image helpers ──────────────────────────────────────────────────────────────
def grab_gray(region: dict, sct) -> np.ndarray:
    raw = sct.grab(region)
    bgr = cv2.cvtColor(np.array(raw), cv2.COLOR_BGRA2BGR)
    return cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)


def grab_bgr(region: dict, sct) -> np.ndarray:
    raw = sct.grab(region)
    return cv2.cvtColor(np.array(raw), cv2.COLOR_BGRA2BGR)


def mean_diff(a: np.ndarray, b: np.ndarray) -> float:
    return float(np.mean(cv2.absdiff(a, b)))


# ── Region selector overlay ────────────────────────────────────────────────────
class RegionSelector:
    def __init__(self, parent: tk.Tk, prompt: str = "Drag to select area  |  ESC = cancel"):
        self.parent = parent
        self.prompt = prompt
        self.result = None
        self._start = None
        self._rect  = None

    def select(self) -> dict | None:
        top = tk.Toplevel(self.parent)
        top.attributes("-fullscreen", True)
        top.attributes("-alpha", 0.25)
        top.configure(bg="black")
        top.attributes("-topmost", True)
        top.focus_force()

        canvas = tk.Canvas(top, cursor="cross", bg="black", highlightthickness=0)
        canvas.pack(fill="both", expand=True)

        tk.Label(top, text=f"  {self.prompt}  ",
                 fg="white", bg="#111111",
                 font=("Segoe UI", 13, "bold")).place(relx=0.5, rely=0.04, anchor="center")

        def on_press(e):
            self._start = (e.x, e.y)
            if self._rect:
                canvas.delete(self._rect)

        def on_drag(e):
            if self._start:
                if self._rect:
                    canvas.delete(self._rect)
                self._rect = canvas.create_rectangle(
                    *self._start, e.x, e.y,
                    outline="#50fa7b", width=2, dash=(4, 2))

        def on_release(e):
            if self._start:
                x1, y1 = self._start
                x2, y2 = e.x, e.y
                w, h = abs(x2 - x1), abs(y2 - y1)
                if w > 10 and h > 10:
                    self.result = {"left": min(x1, x2), "top": min(y1, y2),
                                   "width": w, "height": h}
            top.destroy()

        canvas.bind("<ButtonPress-1>",   on_press)
        canvas.bind("<B1-Motion>",       on_drag)
        canvas.bind("<ButtonRelease-1>", on_release)
        top.bind("<Escape>", lambda _: top.destroy())

        self.parent.wait_window(top)
        return self.result


# ── Quest monitor thread ───────────────────────────────────────────────────────
class Keeper:
    def __init__(self, region: dict, log_fn, cfg: dict):
        self.region      = region
        self._log        = log_fn
        self.rounds      = cfg["rounds"]
        self.round_delay = cfg["round_delay"]
        self.diff_thresh = cfg["diff_thresh"]
        self.cycle_pause = cfg["cycle_pause"]
        self.running     = False
        self._thread     = None
        self.state       = "—"

    def start(self):
        if self.running:
            return
        self.running = True
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()

    def stop(self):
        self.running = False

    def _loop(self):
        cx = self.region["left"] + self.region["width"]  // 2
        cy = self.region["top"]  + self.region["height"] // 2

        with mss.mss() as sct:
            self._log("[Monitor] started", "good")
            while self.running:
                rounds      = self.rounds
                round_delay = self.round_delay
                diff_thresh = self.diff_thresh
                cycle_pause = self.cycle_pause

                frames: list[np.ndarray] = []
                for i in range(rounds):
                    if not self.running:
                        break
                    frames.append(grab_gray(self.region, sct))
                    self._log(f"[Monitor] capture {i + 1}/{rounds}", "info")
                    if i < rounds - 1:
                        time.sleep(round_delay)

                if not self.running or len(frames) < 2:
                    break

                diffs    = [mean_diff(frames[i], frames[i + 1]) for i in range(len(frames) - 1)]
                max_diff = max(diffs)
                diff_str = "  ".join(f"{d:.1f}" for d in diffs)

                if max_diff >= diff_thresh:
                    self.state = "active"
                    self._log(f"[Monitor] diffs: {diff_str}  → ACTIVE", "good")
                else:
                    self.state = "inactive"
                    self._log(f"[Monitor] diffs: {diff_str}  → INACTIVE – clicking", "warn")
                    pydirectinput.click(cx, cy)
                    time.sleep(0.5)

                for _ in range(int(cycle_pause / 0.1)):
                    if not self.running:
                        break
                    time.sleep(0.1)

        self._log("[Monitor] stopped", "warn")
        self.state = "—"


# ── Auto-click scanner thread ──────────────────────────────────────────────────
class Scanner:
    def __init__(self, log_fn, cfg: dict):
        self._log         = log_fn
        self.match_thresh  = cfg["match_thresh"]
        self.scan_interval = cfg["scan_interval"]
        self.click_cooldown= cfg["click_cooldown"]
        self.running       = False
        self._thread       = None
        self._cooldowns: dict[int, float] = {}
        self.templates: list[dict] = []

    def reload_templates(self):
        self.templates = load_templates()

    def start(self):
        if self.running:
            return
        self.reload_templates()
        self.running = True
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()

    def stop(self):
        self.running = False

    def _loop(self):
        with mss.mss() as sct:
            self._log("[Scanner] started", "good")
            while self.running:
                match_thresh   = self.match_thresh
                scan_interval  = self.scan_interval
                click_cooldown = self.click_cooldown

                if not self.templates:
                    self._log("[Scanner] no templates – add a button first", "warn")
                    time.sleep(scan_interval)
                    continue

                monitor     = sct.monitors[1]
                screen_gray = grab_gray(monitor, sct)
                now         = time.time()

                for tmpl in self.templates:
                    tid  = tmpl["id"]
                    name = tmpl["name"]
                    timg = tmpl["img_gray"]

                    th, tw = timg.shape
                    sh, sw = screen_gray.shape
                    if th > sh or tw > sw:
                        continue

                    result = cv2.matchTemplate(screen_gray, timg, cv2.TM_CCOEFF_NORMED)
                    _, max_val, _, max_loc = cv2.minMaxLoc(result)

                    if max_val >= match_thresh:
                        last = self._cooldowns.get(tid, 0)
                        if now - last >= click_cooldown:
                            cx = monitor["left"] + max_loc[0] + tw // 2
                            cy = monitor["top"]  + max_loc[1] + th // 2
                            self._log(f"[Scanner] '{name}' found ({max_val:.2f}) – clicking", "warn")
                            pydirectinput.click(cx, cy)
                            self._cooldowns[tid] = now
                        else:
                            remaining = click_cooldown - (now - last)
                            self._log(f"[Scanner] '{name}' found ({max_val:.2f}) – cooldown {remaining:.1f}s", "info")

                time.sleep(scan_interval)

        self._log("[Scanner] stopped", "warn")


# ── UI helpers ─────────────────────────────────────────────────────────────────
def _btn(parent, text, cmd, bg, fg=WHITE, width=18):
    return tk.Button(parent, text=text, command=cmd,
                     bg=bg, fg=fg, activebackground=bg, activeforeground=fg,
                     font=FONT_B, relief="flat", bd=0,
                     padx=10, pady=8, cursor="hand2", width=width)

def _label(parent, text, fg=WHITE, font=FONT, **kw):
    kw.setdefault("bg", BG)
    return tk.Label(parent, text=text, fg=fg, font=font, **kw)

def _sep(parent):
    return tk.Frame(parent, bg=BG3, height=1)

def _spin(parent, var, from_, to, inc, width=7):
    return tk.Spinbox(parent, textvariable=var,
                      from_=from_, to=to, increment=inc, width=width,
                      bg=BG2, fg=WHITE, insertbackground=WHITE,
                      buttonbackground=BG3, relief="flat", font=FONT_S)

def _row_setting(parent, label_text, var, from_, to, inc):
    row = tk.Frame(parent, bg=BG2)
    row.pack(fill="x", pady=2, padx=6)
    _label(row, label_text, fg=GRAY, font=FONT_S, bg=BG2).pack(side="left")
    _spin(row, var, from_, to, inc).pack(side="right")
    return row


# ── Main app ───────────────────────────────────────────────────────────────────
class App:
    def __init__(self):
        self.root = tk.Tk()
        self.root.title("Xier-Auto-Click")
        self.root.configure(bg=BG)
        self.root.resizable(False, False)

        self.cfg = load_config()
        self.keeper:  Keeper  | None = None
        self.scanner: Scanner | None = None

        self._init_vars()
        self._build_ui()
        self._register_hotkeys()
        self._tick()

    def _init_vars(self):
        cfg = self.cfg
        self._v_rounds        = tk.IntVar(   value=cfg["rounds"])
        self._v_round_delay   = tk.DoubleVar(value=cfg["round_delay"])
        self._v_diff_thresh   = tk.DoubleVar(value=cfg["diff_thresh"])
        self._v_cycle_pause   = tk.DoubleVar(value=cfg["cycle_pause"])
        self._v_match_thresh  = tk.DoubleVar(value=cfg["match_thresh"])
        self._v_scan_interval = tk.DoubleVar(value=cfg["scan_interval"])
        self._v_click_cooldown= tk.DoubleVar(value=cfg["click_cooldown"])

        for var, key, cast in [
            (self._v_rounds,         "rounds",         int),
            (self._v_round_delay,    "round_delay",    float),
            (self._v_diff_thresh,    "diff_thresh",    float),
            (self._v_cycle_pause,    "cycle_pause",    float),
            (self._v_match_thresh,   "match_thresh",   float),
            (self._v_scan_interval,  "scan_interval",  float),
            (self._v_click_cooldown, "click_cooldown", float),
        ]:
            var.trace_add("write", lambda *_, k=key, v=var, c=cast: self._on_setting_change(k, v, c))

    def _on_setting_change(self, key: str, var, cast):
        try:
            val = cast(var.get())
        except (ValueError, tk.TclError):
            return
        self.cfg[key] = val
        self.root.after(1, self._save_cfg)
        # push to running threads immediately
        if self.keeper:
            setattr(self.keeper, key, val)
        if self.scanner:
            setattr(self.scanner, key, val)

    def _save_cfg(self):
        save_config(self.cfg)

    # ── UI ────────────────────────────────────────────────────────────────────
    def _build_ui(self):
        root = self.root

        title_bar = tk.Frame(root, bg=ACCENT, pady=10)
        title_bar.pack(fill="x")
        tk.Label(title_bar, text="🎯  Xier-Auto-Click",
                 bg=ACCENT, fg=WHITE, font=("Segoe UI", 13, "bold")).pack()

        body = tk.Frame(root, bg=BG, padx=16, pady=12)
        body.pack(fill="both", expand=True)

        # ══ Section 1: Quest monitor ══════════════════════════════════════════
        _label(body, "① QUEST BUTTON MONITOR", fg=GRAY, font=("Segoe UI", 8, "bold")).pack(anchor="w")
        _sep(body).pack(fill="x", pady=(2, 8))

        self._region_lbl = _label(body, self._region_text(), fg=YELLOW_C, font=FONT_S)
        self._region_lbl.pack(anchor="w", pady=(0, 6))

        setup_row = tk.Frame(body, bg=BG)
        setup_row.pack(fill="x", pady=(0, 6))
        setup_row.columnconfigure(0, weight=1)
        setup_row.columnconfigure(1, weight=1)
        _btn(setup_row, "📷  Set Quest Region", self._select_quest_region,
             BG3, width=0).grid(row=0, column=0, sticky="ew", padx=(0, 4))
        _btn(setup_row, "✖  Clear", self._clear_quest_region,
             BG3, fg=GRAY, width=0).grid(row=0, column=1, sticky="ew", padx=(4, 0))

        # monitor settings
        mon_cfg = tk.Frame(body, bg=BG2, pady=4)
        mon_cfg.pack(fill="x", pady=(0, 6))
        _row_setting(mon_cfg, "Rounds (captures per cycle)",       self._v_rounds,      1, 10,   1)
        _row_setting(mon_cfg, "Round delay (s between captures)",  self._v_round_delay, 0.5, 10.0, 0.5)
        _row_setting(mon_cfg, "Diff threshold (inactive if below)",self._v_diff_thresh, 0.5, 50.0, 0.5)
        _row_setting(mon_cfg, "Cycle pause (s between cycles)",    self._v_cycle_pause, 1.0, 60.0, 1.0)

        mon_ctrl = tk.Frame(body, bg=BG)
        mon_ctrl.pack(fill="x", pady=(0, 4))
        mon_ctrl.columnconfigure(0, weight=1)
        mon_ctrl.columnconfigure(1, weight=1)
        self._mon_start_btn = _btn(mon_ctrl, "▶  Start Monitor", self.start_keeper,
                                   GREEN, fg="#1e1e2e", width=0)
        self._mon_start_btn.grid(row=0, column=0, sticky="ew", padx=(0, 4))
        self._mon_stop_btn = _btn(mon_ctrl, "■  Stop Monitor", self.stop_keeper,
                                  RED_C, fg=WHITE, width=0)
        self._mon_stop_btn.grid(row=0, column=1, sticky="ew", padx=(4, 0))

        mon_status = tk.Frame(body, bg=BG)
        mon_status.pack(fill="x", pady=(4, 10))
        self._mon_dot = tk.Label(mon_status, text="●", bg=BG, fg=GRAY, font=FONT_B)
        self._mon_dot.pack(side="left")
        self._mon_status_var = tk.StringVar(value="Stopped")
        tk.Label(mon_status, textvariable=self._mon_status_var,
                 bg=BG, fg=WHITE, font=FONT).pack(side="left", padx=6)
        self._mon_state_var = tk.StringVar(value="")
        tk.Label(mon_status, textvariable=self._mon_state_var,
                 bg=BG, fg=GRAY, font=FONT_S).pack(side="right")

        # ══ Section 2: Auto-click scanner ════════════════════════════════════
        _label(body, "② AUTO-CLICK BUTTONS", fg=GRAY, font=("Segoe UI", 8, "bold")).pack(anchor="w")
        _sep(body).pack(fill="x", pady=(2, 8))

        # scanner settings
        scan_cfg = tk.Frame(body, bg=BG2, pady=4)
        scan_cfg.pack(fill="x", pady=(0, 6))
        _row_setting(scan_cfg, "Match threshold (0–1, higher = stricter)", self._v_match_thresh,  0.50, 1.00, 0.05)
        _row_setting(scan_cfg, "Scan interval (s between scans)",           self._v_scan_interval, 0.5,  30.0, 0.5)
        _row_setting(scan_cfg, "Click cooldown (s before re-click)",        self._v_click_cooldown,1.0,  60.0, 1.0)

        # template list
        self._tmpl_outer = tk.Frame(body, bg=BG2)
        self._tmpl_outer.pack(fill="x", pady=(0, 6))
        self._tmpl_list_frame = tk.Frame(self._tmpl_outer, bg=BG2)
        self._tmpl_list_frame.pack(fill="x", padx=6, pady=6)

        _btn(body, "📷  Capture New Button", self._capture_template, BG3).pack(fill="x", pady=(0, 6))

        scan_ctrl = tk.Frame(body, bg=BG)
        scan_ctrl.pack(fill="x", pady=(0, 4))
        scan_ctrl.columnconfigure(0, weight=1)
        scan_ctrl.columnconfigure(1, weight=1)
        self._scan_start_btn = _btn(scan_ctrl, "▶  Start Scanner", self.start_scanner,
                                    GREEN, fg="#1e1e2e", width=0)
        self._scan_start_btn.grid(row=0, column=0, sticky="ew", padx=(0, 4))
        self._scan_stop_btn = _btn(scan_ctrl, "■  Stop Scanner", self.stop_scanner,
                                   RED_C, fg=WHITE, width=0)
        self._scan_stop_btn.grid(row=0, column=1, sticky="ew", padx=(4, 0))

        scan_status = tk.Frame(body, bg=BG)
        scan_status.pack(fill="x", pady=(4, 10))
        self._scan_dot = tk.Label(scan_status, text="●", bg=BG, fg=GRAY, font=FONT_B)
        self._scan_dot.pack(side="left")
        self._scan_status_var = tk.StringVar(value="Stopped")
        tk.Label(scan_status, textvariable=self._scan_status_var,
                 bg=BG, fg=WHITE, font=FONT).pack(side="left", padx=6)

        # ── Log ───────────────────────────────────────────────────────────────
        _sep(body).pack(fill="x", pady=(4, 6))
        log_header = tk.Frame(body, bg=BG)
        log_header.pack(fill="x")
        _label(log_header, "LOG", fg=GRAY, font=("Segoe UI", 8, "bold")).pack(side="left")
        _btn(log_header, "Clear", self._clear_log, BG3, fg=GRAY, width=6).pack(side="right")

        log_frame = tk.Frame(body, bg=BG2, pady=4)
        log_frame.pack(fill="x", pady=(4, 0))
        self._log_box = tk.Text(log_frame, height=8, bg=BG2, fg=WHITE,
                                font=FONT_T, relief="flat", bd=4,
                                state="disabled", wrap="word",
                                insertbackground=WHITE, selectbackground=ACCENT)
        self._log_box.pack(fill="x")
        self._log_box.tag_config("info", foreground=WHITE)
        self._log_box.tag_config("good", foreground=GREEN)
        self._log_box.tag_config("warn", foreground=YELLOW_C)
        self._log_box.tag_config("err",  foreground=RED_C)

        # Footer
        _label(body, "F9 = start all  ·  F10 = stop all",
               fg=GRAY, font=("Segoe UI", 8)).pack(pady=(8, 0))
        _sep(body).pack(fill="x", pady=(10, 6))
        _label(body, "Xier-Auto-Click",
               fg=ACCENT, font=("Segoe UI", 9, "bold")).pack(pady=(0, 2))
        _label(body, "v1.3.0",
               fg=GRAY, font=("Segoe UI", 8)).pack(pady=(0, 4))

        self._refresh_template_list()
        self._update_btn_states()
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

    # ── Template list ─────────────────────────────────────────────────────────
    def _refresh_template_list(self):
        for w in self._tmpl_list_frame.winfo_children():
            w.destroy()

        templates = load_templates()
        if not templates:
            _label(self._tmpl_list_frame, "  No buttons captured yet",
                   fg=GRAY, font=FONT_S, bg=BG2).pack(anchor="w")
            return

        for tmpl in templates:
            row = tk.Frame(self._tmpl_list_frame, bg=BG2)
            row.pack(fill="x", pady=2)

            try:
                img = tmpl["img_gray"]
                h, w = img.shape
                thumb_w = 48
                thumb_h = max(1, int(h * thumb_w / w))
                thumb   = cv2.resize(img, (thumb_w, thumb_h))
                photo   = ImageTk.PhotoImage(Image.fromarray(thumb))
                lbl_img = tk.Label(row, image=photo, bg=BG2, relief="flat", bd=1)
                lbl_img.image = photo
                lbl_img.pack(side="left", padx=(0, 8))
            except Exception:
                pass

            _label(row, tmpl["name"], fg=WHITE, font=FONT_S, bg=BG2).pack(
                side="left", expand=True, anchor="w")

            tid = tmpl["id"]
            tk.Button(row, text="✖",
                      command=lambda t=tid: self._delete_template(t),
                      bg=BG3, fg=RED_C, activebackground=BG3, activeforeground=RED_C,
                      font=FONT_S, relief="flat", bd=0, padx=6, pady=2,
                      cursor="hand2").pack(side="right")

    def _capture_template(self):
        was_running = bool(self.scanner and self.scanner.running)
        self.stop_scanner()

        self.root.withdraw()
        self.root.update()
        region = RegionSelector(
            self.root, "Drag to select the button to capture  |  ESC = cancel"
        ).select()
        self.root.deiconify()

        if not region:
            if was_running:
                self.start_scanner()
            return

        name = simpledialog.askstring(
            "Button name", "Enter a name for this button:",
            parent=self.root,
            initialvalue=f"Button {len(_load_index()) + 1}"
        )
        if not name:
            if was_running:
                self.start_scanner()
            return

        with mss.mss() as sct:
            img_bgr = grab_bgr(region, sct)

        save_template(name.strip(), img_bgr)
        self._log(f"Template '{name}' captured ({region['width']}×{region['height']} px)", "good")
        self._refresh_template_list()
        if was_running:
            self.start_scanner()

    def _delete_template(self, tid: int):
        entries = _load_index()
        name = next((e["name"] for e in entries if e["id"] == tid), str(tid))
        if messagebox.askyesno("Delete", f"Delete template '{name}'?"):
            delete_template(tid)
            self._log(f"Template '{name}' deleted", "warn")
            self._refresh_template_list()
            if self.scanner:
                self.scanner.reload_templates()

    # ── Helpers ───────────────────────────────────────────────────────────────
    def _region_text(self):
        r = self.cfg.get("quest_region")
        if r:
            return f"  ✓  {r['width']}×{r['height']} px at ({r['left']}, {r['top']})"
        return "  —  No region set"

    def _log(self, msg: str, tag: str = "info"):
        def _do():
            self._log_box.config(state="normal")
            self._log_box.insert("end", msg + "\n", tag)
            self._log_box.see("end")
            self._log_box.config(state="disabled")
        self.root.after(0, _do)

    def _clear_log(self):
        self._log_box.config(state="normal")
        self._log_box.delete("1.0", "end")
        self._log_box.config(state="disabled")

    def _update_btn_states(self):
        mon_run  = bool(self.keeper  and self.keeper.running)
        scan_run = bool(self.scanner and self.scanner.running)
        self._mon_start_btn.config( state="disabled" if mon_run  else "normal")
        self._mon_stop_btn.config(  state="normal"   if mon_run  else "disabled")
        self._scan_start_btn.config(state="disabled" if scan_run else "normal")
        self._scan_stop_btn.config( state="normal"   if scan_run else "disabled")
        self._mon_dot.config( fg=GREEN if mon_run  else GRAY)
        self._scan_dot.config(fg=GREEN if scan_run else GRAY)
        self._mon_status_var.set( "Running" if mon_run  else "Stopped")
        self._scan_status_var.set("Running" if scan_run else "Stopped")

    def _tick(self):
        if self.keeper and self.keeper.running:
            self._mon_state_var.set(f"Button: {self.keeper.state}")
        else:
            self._mon_state_var.set("")
        self.root.after(500, self._tick)

    # ── Quest monitor ─────────────────────────────────────────────────────────
    def _select_quest_region(self):
        self.stop_keeper()
        self.root.withdraw()
        self.root.update()
        region = RegionSelector(
            self.root, "Drag to select the quest button area  |  ESC = cancel"
        ).select()
        self.root.deiconify()
        if region:
            self.cfg["quest_region"] = region
            self._save_cfg()
            self._region_lbl.config(text=self._region_text())
            self._log(f"Quest region set: {region['width']}×{region['height']} px", "good")
        self._update_btn_states()

    def _clear_quest_region(self):
        self.stop_keeper()
        self.cfg.pop("quest_region", None)
        self._save_cfg()
        self._region_lbl.config(text=self._region_text())
        self._log("Quest region cleared", "warn")
        self._update_btn_states()

    def start_keeper(self):
        region = self.cfg.get("quest_region")
        if not region:
            messagebox.showwarning("No region", "Please set the quest button region first.")
            return
        if self.keeper and self.keeper.running:
            return
        self.keeper = Keeper(region, self._log, self.cfg)
        self.keeper.start()
        self._update_btn_states()

    def stop_keeper(self):
        if self.keeper:
            self.keeper.stop()
        self._update_btn_states()

    # ── Scanner ───────────────────────────────────────────────────────────────
    def start_scanner(self):
        if self.scanner and self.scanner.running:
            return
        self.scanner = Scanner(self._log, self.cfg)
        self.scanner.start()
        self._update_btn_states()

    def stop_scanner(self):
        if self.scanner:
            self.scanner.stop()
        self._update_btn_states()

    # ── Hotkeys ───────────────────────────────────────────────────────────────
    def _register_hotkeys(self):
        keyboard.add_hotkey("f9",  self._start_all)
        keyboard.add_hotkey("f10", self._stop_all)

    def _start_all(self):
        self.start_keeper()
        self.start_scanner()

    def _stop_all(self):
        self.stop_keeper()
        self.stop_scanner()

    def _on_close(self):
        self._stop_all()
        keyboard.unhook_all()
        self.root.destroy()

    def run(self):
        self._log("Ready.  Set quest region and/or capture buttons to begin.", "warn")
        self.root.mainloop()


if __name__ == "__main__":
    App().run()
