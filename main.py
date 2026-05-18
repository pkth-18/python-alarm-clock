# ============================================================
#  Alarm Clock Application
#  By: Kamantigue, Alessandra & Tiocao, Princess Kathrine
# ============================================================

import tkinter as tk
from tkinter import simpledialog, messagebox
from PIL import Image, ImageTk, ImageFont, ImageDraw
import pygame
import time
import os
import threading

# ─────────────────────────────────────────────
# File paths (relative to this script's folder)
# ─────────────────────────────────────────────
BASE_DIR   = os.path.dirname(os.path.abspath(__file__))
BG_IMAGE   = os.path.join(BASE_DIR, "assets", "images", "alarm_background.png")
CLOCK_IMG  = os.path.join(BASE_DIR, "assets", "images", "alarm_clock.png")
ALARM_SND  = os.path.join(BASE_DIR, "assets", "audio", "alarm_clock_sound.mp3")

# ─────────────────────────────────────────────
# Window & layout settings
# ─────────────────────────────────────────────
WIN_WIDTH   = 480
WIN_HEIGHT  = 520          # tighter – no dead space at bottom

# Clock image rendered size (keep aspect ratio 978:1001 ≈ 0.977)
CLOCK_W     = 420
CLOCK_H     = int(CLOCK_W * 1001 / 978)   # ≈ 430

# Clock image is centred horizontally; top margin
CLOCK_X     = (WIN_WIDTH - CLOCK_W) // 2   # 30
CLOCK_Y     = 20

# ── Original image dimensions (for coordinate mapping) ──────
ORIG_W, ORIG_H = 978, 1001

# ── Button hotspot centres in original image coordinates ────
# Purple  (Set Alarm)  : centre ~(223, 434), radius ~70
# Green   (Snooze)     : bbox   x:328-658, y:330-499
# Yellow  (Stop Alarm) : bbox   x:691-825, y:330-411
_BTN_ORIG = {
    "set":    dict(x1=107, y1=330, x2=339, y2=539),
    "snooze": dict(x1=328, y1=330, x2=658, y2=499),
    "stop":   dict(x1=691, y1=330, x2=825, y2=411),
}

# ── Screen area in original image coordinates ───────────────
# x: 130-859  y: 560-846  → centre (494, 703)
SCREEN_ORIG = dict(x1=130, y1=560, x2=859, y2=846)


def _scale(v_orig, dim_orig, dim_new):
    """Scale a coordinate from original image space → rendered size."""
    return int(v_orig * dim_new / dim_orig)


def _btn_canvas(key):
    """Return canvas coordinates (x1,y1,x2,y2) for a button hotspot."""
    b = _BTN_ORIG[key]
    x1 = CLOCK_X + _scale(b["x1"], ORIG_W, CLOCK_W)
    y1 = CLOCK_Y + _scale(b["y1"], ORIG_H, CLOCK_H)
    x2 = CLOCK_X + _scale(b["x2"], ORIG_W, CLOCK_W)
    y2 = CLOCK_Y + _scale(b["y2"], ORIG_H, CLOCK_H)
    return x1, y1, x2, y2


def _screen_canvas():
    """Return canvas coordinates for the clock screen area."""
    s = SCREEN_ORIG
    x1 = CLOCK_X + _scale(s["x1"], ORIG_W, CLOCK_W)
    y1 = CLOCK_Y + _scale(s["y1"], ORIG_H, CLOCK_H)
    x2 = CLOCK_X + _scale(s["x2"], ORIG_W, CLOCK_W)
    y2 = CLOCK_Y + _scale(s["y2"], ORIG_H, CLOCK_H)
    return x1, y1, x2, y2


# ============================================================
#  AlarmClock class
# ============================================================
class AlarmClock:
    def __init__(self, root):
        self.root = root
        self.root.title("Alarm Clock")
        self.root.resizable(False, False)
        self.root.configure(bg="#fde8e8")   # pastel pink matches bg image

        # ── Centre window on screen ──────────────────────────
        screen_w = self.root.winfo_screenwidth()
        screen_h = self.root.winfo_screenheight()
        x = (screen_w - WIN_WIDTH)  // 2
        y = (screen_h - WIN_HEIGHT) // 2
        self.root.geometry(f"{WIN_WIDTH}x{WIN_HEIGHT}+{x}+{y}")

        # ── Alarm state ──────────────────────────────────────
        self.alarm_time   = None
        self.alarm_active = False
        self.snoozed      = False

        # ── pygame mixer ─────────────────────────────────────
        pygame.mixer.init()

        # ── Build UI ─────────────────────────────────────────
        self._build_ui()
        self._update_clock()

    # ──────────────────────────────────────────────────────────
    #  UI construction
    # ──────────────────────────────────────────────────────────
    def _build_ui(self):
        # ── Full-window canvas ───────────────────────────────
        self.canvas = tk.Canvas(
            self.root,
            width=WIN_WIDTH,
            height=WIN_HEIGHT,
            highlightthickness=0,
            bg="#fde8e8"
        )
        self.canvas.pack(fill="both", expand=True)

        # ── Background image ─────────────────────────────────
        try:
            bg_pil = Image.open(BG_IMAGE).resize((WIN_WIDTH, WIN_HEIGHT), Image.LANCZOS)
            self.bg_photo = ImageTk.PhotoImage(bg_pil)
            self.canvas.create_image(0, 0, anchor="nw", image=self.bg_photo)
        except FileNotFoundError:
            self.canvas.configure(bg="#fde8e8")

        # ── Clock image ──────────────────────────────────────
        try:
            clk_pil = Image.open(CLOCK_IMG).resize((CLOCK_W, CLOCK_H), Image.LANCZOS)
            self.clock_photo = ImageTk.PhotoImage(clk_pil)
            self.canvas.create_image(CLOCK_X, CLOCK_Y, anchor="nw",
                                     image=self.clock_photo)
        except FileNotFoundError:
            print(f"[Warning] Clock image not found: {CLOCK_IMG}")

        # ── Calculate screen area in canvas coordinates ──────
        sx1, sy1, sx2, sy2 = _screen_canvas()
        scr_cx = (sx1 + sx2) // 2
        scr_cy = (sy1 + sy2) // 2
        scr_h  = sy2 - sy1    # ≈ 82 px at this scale

        # ── Time text directly on the screen area ───────────
        time_font_size = max(10, scr_h // 3)
        self.time_text_id = self.canvas.create_text(
            scr_cx,
            scr_cy - scr_h // 8,
            text="00:00:00",
            font=("Courier", time_font_size, "bold"),
            fill="#1a1a2e",
            anchor="center",
            tags="clock_text"
        )

        # ── Alarm info text (lower part of screen) ───────────
        info_font_size = max(8, scr_h // 5)
        self.alarm_text_id = self.canvas.create_text(
            scr_cx,
            scr_cy + scr_h // 4,
            text="No alarm set",
            font=("Courier", info_font_size),
            fill="#4a3f5c",
            anchor="center",
            tags="alarm_text"
        )

        # ── Status / ringing text (just below the clock img) ─
        self.status_text_id = self.canvas.create_text(
            WIN_WIDTH // 2,
            CLOCK_Y + CLOCK_H + 18,
            text="",
            font=("Courier", 11, "bold"),
            fill="#cc2a2a",
            anchor="center",
            tags="status_text"
        )

        # ── Invisible hotspot rectangles ─────────────────────
        for key, cmd in [
            ("set",    self._set_alarm),
            ("snooze", self._snooze),
            ("stop",   self._stop_alarm),
        ]:
            x1, y1, x2, y2 = _btn_canvas(key)
            tag = f"btn_{key}"
            # Transparent rectangle (no fill, no outline)
            rect_id = self.canvas.create_rectangle(
                x1, y1, x2, y2,
                fill="", outline="", tags=tag
            )
            # Bind click to both tag and rectangle
            self.canvas.tag_bind(tag, "<Button-1>", lambda e, c=cmd: c())
            self.canvas.tag_bind(tag, "<Enter>",
                lambda e, t=tag: self.canvas.config(cursor="hand2"))
            self.canvas.tag_bind(tag, "<Leave>",
                lambda e: self.canvas.config(cursor=""))

    # ──────────────────────────────────────────────────────────
    #  Live clock updater
    # ──────────────────────────────────────────────────────────
    def _update_clock(self):
        current_time = time.strftime("%H:%M:%S")
        self.canvas.itemconfig(self.time_text_id, text=current_time)

        if self.alarm_time and not self.alarm_active:
            if current_time[:5] == self.alarm_time:
                self._ring_alarm()

        self.root.after(1000, self._update_clock)

    # ──────────────────────────────────────────────────────────
    #  Helper: update alarm info label
    # ──────────────────────────────────────────────────────────
    def _set_alarm_info(self, text):
        self.canvas.itemconfig(self.alarm_text_id, text=text)

    def _set_status(self, text):
        self.canvas.itemconfig(self.status_text_id, text=text)

    # ──────────────────────────────────────────────────────────
    #  Button callbacks
    # ──────────────────────────────────────────────────────────
    def _set_alarm(self):
        user_input = simpledialog.askstring(
            "Set Alarm",
            "Enter alarm time (HH:MM in 24-hour format):",
            parent=self.root
        )
        if user_input is None:
            return
        try:
            parts = user_input.strip().split(":")
            assert len(parts) == 2
            hh, mm = int(parts[0]), int(parts[1])
            assert 0 <= hh <= 23 and 0 <= mm <= 59
        except (ValueError, AssertionError):
            messagebox.showerror("Invalid Time",
                                 "Please enter a valid time as HH:MM\n(e.g. 07:30 or 14:45)")
            return

        self.alarm_time   = f"{hh:02d}:{mm:02d}"
        self.alarm_active = False
        self.snoozed      = False
        self._set_alarm_info(f"Alarm: {self.alarm_time}")
        self._set_status("")
        print(f"[Info] Alarm set for {self.alarm_time}")

    def _ring_alarm(self):
        self.alarm_active = True
        self._set_status("* ALARM RINGING! *")
        threading.Thread(target=self._play_sound, daemon=True).start()

    def _play_sound(self):
        try:
            pygame.mixer.music.load(ALARM_SND)
            pygame.mixer.music.play(loops=-1)
        except Exception as e:
            print(f"[Error] Could not play alarm sound: {e}")

    def _snooze(self):
        if not self.alarm_active and self.alarm_time is None:
            messagebox.showinfo("Snooze", "No alarm is currently ringing.")
            return
        pygame.mixer.music.stop()
        self.alarm_active = False
        if self.alarm_time:
            hh, mm = map(int, self.alarm_time.split(":"))
            mm += 5
            if mm >= 60:
                mm -= 60
                hh = (hh + 1) % 24
            self.alarm_time = f"{hh:02d}:{mm:02d}"
        self._set_alarm_info(f"Snoozed -> {self.alarm_time}")
        self._set_status("Snoozed 5 min")
        print(f"[Info] Alarm snoozed. Next ring at {self.alarm_time}")

    def _stop_alarm(self):
        pygame.mixer.music.stop()
        self.alarm_active = False
        self.alarm_time   = None
        self._set_alarm_info("No alarm set")
        self._set_status("Alarm stopped.")
        print("[Info] Alarm stopped.")


# ============================================================
#  Entry point
# ============================================================
if __name__ == "__main__":
    root = tk.Tk()
    app  = AlarmClock(root)
    root.mainloop()