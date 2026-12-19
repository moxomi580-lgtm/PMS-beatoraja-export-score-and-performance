import os
import sys
import urllib.parse
import tkinter as tk
import burger_math as bm


DIR = bm.DIR
DECAY = bm.DECAY
UNIT = bm.UNIT
THEME = bm.THEME

WIN32_PLATFORM = "win32"
SW_HIDE = 0


PLAYER_FOLDER_NAME = "player"
SCORE_DB_NAME = "score.db"
FILE_URI_PREFIX = "file:///"
FILE_URI_PREFIX_LEN = 8


HUD_FONT_CANDIDATES = (
    "C:/Windows/Fonts/meiryob.ttc",
    "C:/Windows/Fonts/msgothic.ttc",
    "C:/Windows/Fonts/YuGothB.ttc",
    "C:/Windows/Fonts/seguisb.ttf",
    "C:/Windows/Fonts/arialbd.ttf"
)
EMOJI_FONT_PATH = "C:/Windows/Fonts/seguiemj.ttf"
TOTAL_FONT_SIZE = 22
RECENT_FONT_SIZE = 15
LARGE_BURGER_SIZE = 24
SMALL_BURGER_SIZE = 17
EMOJI_SIZE_SCALE = 1.15
EMOJI_DRAW_OFFSET = 4


BG_MAIN = THEME["bg_main"]
TEXT_PRIMARY = THEME["text_primary"]
TEXT_SECONDARY = THEME["text_secondary"]
BORDER_MAIN = THEME["border_main"]
DANGER_FG = THEME["danger_fg"]
DANGER_BG = THEME["danger_bg"]
STROKE_MAIN = THEME["bg_main"]

WINDOW_ALPHA = 0.92
WINDOW_START_POS = "+20+20"
POLL_INTERVAL_MS = 2000
TOTAL_CARD_MIN_W = 340
TOTAL_CARD_MIN_H = 40
TOTAL_CARD_PAD_X = 14
TOTAL_CARD_PAD_W = 28
TOTAL_CARD_PAD_H = 14
RECENT_CARD_MIN_W = 380
RECENT_CARD_HEIGHT = 38
RECENT_TEXT_PAD_X = 14
BANNER_BRIGHTNESS = 0.62
RECENT_TITLE_MAX_CHARS = 24
TEXT_STROKE_WIDTH = 2
BURGER_GAP_PX = 2
BURGER_PASTE_ADVANCE_PX = 3


if sys.platform == WIN32_PLATFORM:
    try:
        import ctypes
        console_hwnd = ctypes.windll.kernel32.GetConsoleWindow()
        if console_hwnd:
            ctypes.windll.user32.ShowWindow(console_hwnd, SW_HIDE)
    except Exception:
        pass


try:
    from PIL import Image, ImageTk, ImageEnhance, ImageOps, ImageDraw, ImageFont
    HAS_PIL = True
except Exception:
    HAS_PIL = False



def uri_to_local_path(uri):
    
    if not uri:
        return ""
    if not uri.startswith(FILE_URI_PREFIX):
        return ""

    encoded_part = uri[FILE_URI_PREFIX_LEN:]
    raw_path = urllib.parse.unquote(encoded_part)
    local_path = os.path.normpath(raw_path)

    if os.path.isfile(local_path):
        return local_path
    return ""

def load_hud_font(size):
    
    for font_path in HUD_FONT_CANDIDATES:
        if os.path.exists(font_path):
            try:
                loaded_font = ImageFont.truetype(font_path, size)
                return loaded_font
            except Exception:
                pass

    default_font = ImageFont.load_default()
    return default_font

def make_color_burger(size):
    
    if not HAS_PIL:
        return None

    if os.path.exists(EMOJI_FONT_PATH):
        try:
            emoji_px = int(size * EMOJI_SIZE_SCALE)
            efont = ImageFont.truetype(EMOJI_FONT_PATH, emoji_px)
            pad_size = size * 2
            canvas = Image.new("RGBA", (pad_size, pad_size), (0, 0, 0, 0))
            draw = ImageDraw.Draw(canvas)
            draw.text((EMOJI_DRAW_OFFSET, EMOJI_DRAW_OFFSET), UNIT, font=efont, embedded_color=True)

            bbox = canvas.getbbox()
            if bbox is not None:
                cropped = canvas.crop(bbox)
                resized = cropped.resize((size, size), Image.LANCZOS)
                return resized
        except Exception:
            pass

    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    drawer = ImageDraw.Draw(img)
    s = size

    bun_top_box = [int(s * 0.1), int(s * 0.1), int(s * 0.9), int(s * 0.65)]
    drawer.pieslice(bun_top_box, 180, 360, fill="#e69b3a", outline="#3b1e08")

    lettuce_box = [int(s * 0.08), int(s * 0.40), int(s * 0.92), int(s * 0.50)]
    drawer.rectangle(lettuce_box, fill="#4ade80")

    cheese_points = [
        (int(s * 0.12), int(s * 0.50)),
        (int(s * 0.88), int(s * 0.50)),
        (int(s * 0.55), int(s * 0.64))
    ]
    drawer.polygon(cheese_points, fill="#facc15")

    patty_box = [int(s * 0.10), int(s * 0.54), int(s * 0.90), int(s * 0.72)]
    drawer.rounded_rectangle(patty_box, radius=3, fill="#6b3416")

    bun_bot_box = [int(s * 0.12), int(s * 0.73), int(s * 0.88), int(s * 0.88)]
    drawer.rounded_rectangle(bun_bot_box, radius=3, fill="#d98a2b")

    return img

def measure_rich_text(draw, text, font, burger_img, stroke_width=0):
    
    parts = text.split(UNIT)
    num_parts = len(parts)
    total_w = 0
    max_h = 0
    burger_w = burger_img.width if burger_img is not None else 0

    for idx in range(num_parts):
        part = parts[idx]
        if part != "":
            bbox = draw.textbbox((0, 0), part, font=font, stroke_width=stroke_width)
            part_w = bbox[2] - bbox[0]
            part_h = bbox[3] - bbox[1]
            total_w = total_w + part_w
            if part_h > max_h:
                max_h = part_h

        has_more_parts = idx < (num_parts - 1)
        if has_more_parts and burger_img is not None:
            total_w = total_w + burger_w + BURGER_GAP_PX
            if burger_img.height > max_h:
                max_h = burger_img.height

    return total_w, max_h

def draw_rich_text(canvas, x, y, text, font, fill, burger_img, stroke_width=0, stroke_fill=None):
    
    draw = ImageDraw.Draw(canvas)
    parts = text.split(UNIT)
    num_parts = len(parts)
    cur_x = x

    sample_bbox = draw.textbbox((0, 0), "Ag", font=font, stroke_width=stroke_width)
    line_h = sample_bbox[3] - sample_bbox[1]

    for idx in range(num_parts):
        part = parts[idx]
        if part != "":
            draw_y = y - sample_bbox[1]
            draw.text(
                (cur_x, draw_y),
                part,
                font=font,
                fill=fill,
                stroke_width=stroke_width,
                stroke_fill=stroke_fill
            )
            part_bbox = draw.textbbox((0, 0), part, font=font, stroke_width=stroke_width)
            part_w = part_bbox[2] - part_bbox[0]
            cur_x = cur_x + part_w

        has_more_parts = idx < (num_parts - 1)
        if has_more_parts and burger_img is not None:
            vertical_offset = max(0, (line_h - burger_img.height) // 2)
            burger_y = y + vertical_offset
            paste_pos = (int(cur_x + 1), int(burger_y))
            canvas.paste(burger_img, paste_pos, burger_img)
            cur_x = cur_x + burger_img.width + BURGER_PASTE_ADVANCE_PX





class CompanionHUD:
    def __init__(self):
        
        self.player_dir, self.player_name = bm.get_player()
        self.score_db = os.path.join(DIR, PLAYER_FOLDER_NAME, self.player_dir, SCORE_DB_NAME)

        
        self.meta, self.levels, self.insane_q_tags = bm.load_static_data()
        self.chart_cache = dict()
        self.last_mtime = 0
        self.total_tk = None
        self.banner_tk = None
        self._x = 0
        self._y = 0

        if HAS_PIL:
            self.font_total = load_hud_font(TOTAL_FONT_SIZE)
            self.font_recent = load_hud_font(RECENT_FONT_SIZE)
            self.burger_lg = make_color_burger(LARGE_BURGER_SIZE)
            self.burger_sm = make_color_burger(SMALL_BURGER_SIZE)
        else:
            self.font_total = None
            self.font_recent = None
            self.burger_lg = None
            self.burger_sm = None

        
        self.root = tk.Tk()
        self.root.overrideredirect(True)
        self.root.attributes("-topmost", True)
        self.root.attributes("-alpha", WINDOW_ALPHA)
        self.root.configure(bg=BG_MAIN, highlightbackground=BORDER_MAIN, highlightthickness=1)
        self.root.geometry(WINDOW_START_POS)

        
        self.top_bar = tk.Frame(self.root, bg=BG_MAIN)
        self.top_bar.pack(fill="x", anchor="w")

        self.lbl_total = tk.Label(
            self.top_bar,
            text=f"{self.player_name}: --{UNIT}",
            font=("Segoe UI", 20, "bold"),
            fg=TEXT_PRIMARY,
            bg=BG_MAIN,
            padx=14,
            pady=6
        )
        self.lbl_total.pack(side="left", anchor="w")

        
        self.btn_close = tk.Label(
            self.top_bar,
            text="✕",
            font=("Segoe UI", 13, "bold"),
            fg=TEXT_PRIMARY,
            bg=BG_MAIN,
            padx=10,
            pady=4,
            cursor="hand2"
        )
        self.btn_close.pack(side="right", anchor="ne")
        self.btn_close.bind("<Button-1>", self.close_hud)
        self.btn_close.bind("<Enter>", lambda e: self.btn_close.config(fg=DANGER_FG, bg=DANGER_BG))
        self.btn_close.bind("<Leave>", lambda e: self.btn_close.config(fg=TEXT_PRIMARY, bg=BG_MAIN))

        self.lbl_recent = tk.Label(
            self.root,
            text=f"Recent: --{UNIT}",
            font=("Segoe UI", 13, "bold"),
            fg=TEXT_SECONDARY,
            bg=BG_MAIN,
            padx=14,
            pady=6,
            highlightbackground=BORDER_MAIN,
            highlightthickness=1
        )
        self.lbl_recent.pack(fill="x", anchor="w")

        
        drag_widgets = (self.root, self.top_bar, self.lbl_total, self.lbl_recent)
        for widget in drag_widgets:
            widget.bind("<Button-1>", self.start_move)
            widget.bind("<B1-Motion>", self.do_move)

        self.poll()
        self.root.mainloop()

    def make_total_card(self, text):
        
        if not HAS_PIL:
            return None

        try:
            dummy = Image.new("RGBA", (10, 10))
            dummy_draw = ImageDraw.Draw(dummy)
            tw, th = measure_rich_text(dummy_draw, text, self.font_total, self.burger_lg)

            card_w = max(tw + TOTAL_CARD_PAD_W, TOTAL_CARD_MIN_W)
            card_h = max(th + TOTAL_CARD_PAD_H, TOTAL_CARD_MIN_H)
            img = Image.new("RGBA", (card_w, card_h), (0, 0, 0, 255))

            text_y = max(2, (card_h - th) // 2)
            draw_rich_text(img, TOTAL_CARD_PAD_X, text_y, text, self.font_total, TEXT_PRIMARY, self.burger_lg)

            photo = ImageTk.PhotoImage(img)
            return photo
        except Exception:
            return None

    def make_recent_card(self, b_uri, text, width, height):
        
        if not HAS_PIL:
            return None
        if width <= 1 or height <= 1:
            return None

        try:
            local_path = uri_to_local_path(b_uri)
            if local_path != "":
                bg = Image.open(local_path).convert("RGBA")
                bg = ImageOps.fit(bg, (width, height), method=Image.LANCZOS, centering=(0.5, 0.5))
                bg = ImageEnhance.Brightness(bg).enhance(BANNER_BRIGHTNESS)
            else:
                bg = Image.new("RGBA", (width, height), (0, 0, 0, 255))

            dummy = Image.new("RGBA", (10, 10))
            dummy_draw = ImageDraw.Draw(dummy)
            _, th = measure_rich_text(dummy_draw, text, self.font_recent, self.burger_sm, stroke_width=TEXT_STROKE_WIDTH)
            text_y = max(2, (height - th) // 2)

            draw_rich_text(
                bg,
                RECENT_TEXT_PAD_X,
                text_y,
                text,
                self.font_recent,
                TEXT_SECONDARY,
                self.burger_sm,
                stroke_width=TEXT_STROKE_WIDTH,
                stroke_fill=STROKE_MAIN
            )

            photo = ImageTk.PhotoImage(bg)
            return photo
        except Exception:
            return None

    def start_move(self, e):
        
        self._x = e.x
        self._y = e.y

    def do_move(self, e):
        
        cur_win_x = self.root.winfo_x()
        cur_win_y = self.root.winfo_y()
        new_x = cur_win_x + e.x - self._x
        new_y = cur_win_y + e.y - self._y
        self.root.geometry(f"+{new_x}+{new_y}")

    def close_hud(self, e=None):
        
        self.root.destroy()

    def poll(self):
        
        try:
            if os.path.exists(self.score_db):
                mtime = os.path.getmtime(self.score_db)
                if mtime != self.last_mtime:
                    eval_result = bm.evaluate_scores(
                        self.score_db,
                        self.meta,
                        self.levels,
                        self.insane_q_tags,
                        self.chart_cache
                    )
                    self.last_mtime = mtime

                    plays = eval_result[0]
                    top = eval_result[1]
                    total = eval_result[2]
                    avg_skill = eval_result[3]
                    recent_sha = eval_result[4]
                    recent = eval_result[5]

                    skill_str = bm.format_skill_lv(avg_skill)

                    
                    gained = 0.0
                    if recent_sha is not None:
                        num_top = len(top)
                        for rank_idx in range(num_top):
                            top_entry = top[rank_idx]
                            entry_sha = top_entry[14]
                            if entry_sha == recent_sha:
                                entry_val = top_entry[0]
                                rank_weight = DECAY ** rank_idx
                                gained = entry_val * rank_weight
                                break

                    total_txt = f"{self.player_name}: {total:,.2f}{UNIT}  (+{gained:.2f}{UNIT})  |  {skill_str}"
                    t_img = self.make_total_card(total_txt)
                    if t_img is not None:
                        self.total_tk = t_img
                        self.lbl_total.config(image=self.total_tk, text="", padx=0, pady=0)
                    else:
                        self.lbl_total.config(text=total_txt, image="", padx=14, pady=6)

                    if recent is not None:
                        val = recent[0]
                        lbl = recent[1]
                        title = recent[2]

                        
                        full_lbl = lbl
                        is_est = lbl.startswith("~lv")
                        b_uri = ""
                        for play_row in plays:
                            row_title = play_row[5]
                            row_term_diff = play_row[12]
                            if row_title == title and row_term_diff == lbl:
                                full_lbl = play_row[1]
                                is_est = play_row[10]
                                b_uri = play_row[7]
                                break

                        
                        if is_est:
                            if " ...stated " in full_lbl:
                                clean_lbl = full_lbl.replace(" ...stated ", " || ")
                            else:
                                clean_lbl = full_lbl.replace(" (", " (~")
                                clean_lbl = clean_lbl.replace(" | ", " || ")
                        else:
                            clean_lbl = full_lbl.replace(" (", " (~")
                            clean_lbl = clean_lbl.replace(" -> ", " -> ~")
                            clean_lbl = clean_lbl.replace(" | ", " || ")
                            if " / " in clean_lbl and " -> " in clean_lbl:
                                split_parts = clean_lbl.split(" -> ", 1)
                                left_tags = split_parts[0]
                                right_side = split_parts[1]
                                first_tag = left_tags.split(" / ")[0]
                                clean_lbl = f"{first_tag} -> {right_side}"
                            elif " / " in clean_lbl and " (~" in clean_lbl:
                                split_parts = clean_lbl.split(" (~", 1)
                                left_tags = split_parts[0]
                                right_side = split_parts[1]
                                first_tag = left_tags.split(" / ")[0]
                                clean_lbl = f"{first_tag} (~{right_side}"

                        short_title = title[:RECENT_TITLE_MAX_CHARS]
                        recent_txt = f"Recent: {val:.2f}{UNIT} ({clean_lbl} - {short_title})"

                        self.root.update_idletasks()
                        req_w = self.top_bar.winfo_reqwidth()
                        card_w = max(req_w, RECENT_CARD_MIN_W)
                        card_h = RECENT_CARD_HEIGHT

                        card_img = self.make_recent_card(b_uri, recent_txt, card_w, card_h)
                        if card_img is not None:
                            self.banner_tk = card_img
                            self.lbl_recent.config(image=self.banner_tk, text="", padx=0, pady=0)
                        else:
                            self.banner_tk = None
                            self.lbl_recent.config(text=recent_txt, image="", padx=14, pady=6)
        except Exception as err:
            self.lbl_recent.config(text=f"Syncing... ({err})", image="", padx=14, pady=6)

        self.root.after(POLL_INTERVAL_MS, self.poll)

if __name__ == "__main__":
    CompanionHUD()
