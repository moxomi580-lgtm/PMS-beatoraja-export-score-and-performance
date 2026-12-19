import sqlite3
import json
import gzip
import glob
import os
import re
import urllib.parse
import math

# using beatoraja 0.8.8 java with full sdk
# CONSTANTS
# color
THEME = {
    "bg_main": "#000000",          # main page and overlay background
    "bg_panel": "#000000",         # primary panel, table cell, and button fill
    "bg_panel_alt": "#120f06",     # alternating column and subheader fill
    "bg_hover": "#2b220a",         # row highlight when hovering with mouse
    "bg_btn_hover": "#241c08",     # button highlight when hovering
    "bg_header_hover": "#33280c",  # column header highlight when hovering
    "border_main": "#ffd700",      # outer borders and main outlines
    "border_subtle": "#33290e",    # inner grid lines
    "text_primary": "#ffd700",     # main headings, totals, and active labels
    "text_secondary": "#f5f5f5",   # standard body text and secondary labels
    "text_hover": "#fff3b0",       # bright text when hovering over a row
    "text_estimated": "#ffae00",   # text color for unranked/estimated levels
    "text_muted": "#6e6244",       # dimmed text for empty unweighted slots
    "danger_fg": "#ffffff",        # close button text on hover
    "danger_bg": "#7f1d1d"         # close button fill on hover
}

# folder paths and file names
DIR = os.path.dirname(os.path.abspath(__file__))
PLAYER_FOLDER_NAME = "player"
SCORE_DB_NAME = "score.db"
PLAYER_DB_NAME = "player.db"
PLAYER_CONFIG_NAME = "config_player.json"
SONG_DB_NAME = "songdata.db"
TABLE_FOLDER_NAME = "table"
DEFAULT_TABLE_FILE = "default.json"
DEFAULT_PLAYER_FOLDER = "player1"

# main rating settings
DECAY = 0.95                   # each lower rank multiplies score weight by 0.95
TOP_N = 200                    # only your top 200 scores count toward total rating
SHOW_N = 20                    # how many top scores to show in the terminal
UNIT = "🍔"                    # icon shown next to rating numbers
BASE_BURGER_SCORE = 400.0      # starting burger value for a level 45 FC at 90% accuracy
BASE_ACCURACY = 0.90           # reference accuracy (90%)
ACCURACY_EXPONENT = 3.25        # how much higher accuracy boosts burger points
SKILL_ACC_EXPONENT = 0.40      # how much accuracy affects your skill level number
SKILL_CLEAR_EXPONENT = 0.05    # how much clear lamps affect your skill level number
CLEAR_DIVISOR = 1.25           # makes a regular full combo equal 1.00x

# accuracy full combo bonus thresholds
FC_ACC_LOW = 0.70
FC_ACC_MID = 0.90
FC_ACC_HIGH = 1.00
FC_MULT_LOW = 1.10
FC_MULT_MID = 1.25
FC_MULT_HIGH = 1.40

# bonus multipliers for perfect and max clears (FC uses accuracy scaling)
CLEAR_MULT = {9: 1.30, 10: 1.35}
DEFAULT_CLEAR_MULT = 1.0

# short 2-letter tags for terminal display
FC_TAG = {8: "FC", 9: "PF", 10: "MX"}

# full clear lamp names for the html table
LAMPS = {
    1: "FAIL", 2: "A-EZ", 3: "L-AS", 4: "EASY", 5: "NORM",
    6: "HARD", 7: "EX-H", 8: "FC", 9: "PERF", 10: "MAX"
}

# maps song channel codes to the 9 pop'n music button columns (0 to 8)
PMS_COL = {
    "11": 0, "12": 1, "13": 2, "14": 3, "15": 4,
    "18": 5, "19": 6, "16": 7, "17": 8,
    "22": 5, "23": 6, "24": 7, "25": 8,
    "51": 0, "52": 1, "53": 2, "54": 3, "55": 4,
    "58": 5, "59": 6, "56": 7, "57": 8,
    "62": 5, "63": 6, "64": 7, "65": 8
}
NUM_PMS_BUTTONS = 9
EXPECTED_MISS_MIN_CHORD = 8    # impossible chord = expected miss
MAX_PLAYABLE_CHORD_NOTES = 4   # max buttons reachable at once with two hands
VIRTUAL_FC_MISS_RATIO = 0.65   # 65 percent of expected miss notes per chord

# difficulty table prefixes and text tags
INSANE_PREFIXES = ("●", "発狂", "P●", "p●")
NORMAL_PREFIXES = ("lv", "Lv", "LV", "Ｌｖ", "○", "PLv", "Plv")
INSANE_KEYWORD = "insane"
INSANE_KANJI = "発狂"
PMS_KEYWORD = "pms"

# unnumbered folder difficulty ranges: (prefix, lowest level, highest level, folder type)
UNNUMBERED_TABLE_RANGES = (
    ("★★", 49.0, 65.0, "bms"),
    ("★", 42.0, 58.0, "bms"),
    ("st", 47.5, 62.0, "bms"),
    ("sl", 42.0, 52.0, "bms"),
    ("▽", 25.0, 46.0, "bms")
)

# numbered non-pop'n table conversion numbers: (prefix, base level, step per level)
NUMBERED_TABLE_FORMULAS = (
    ("★★", 49.0, 0.40),
    ("★", 42.0, 0.45),
    ("st", 47.5, 0.50),
    ("sl", 42.0, 0.45),
    ("▽", 25.0, 1.40)
)

# magic numbers yay
# insane pop'n curve numbers (turns P●1..25 into pop'n level numbers)
INSANE_BASE_LEVEL = 45.2
INSANE_LINEAR_MULT = 0.60
INSANE_QUAD_MULT = 0.011
INSANE_PLUS_OFFSET = 0.4

# normal pop'n table numbers
NORMAL_MAX_BASE = 52.0
NORMAL_PLUS_OFFSET = 0.25

# pattern difficulty guessing numbers
MIN_DIFFICULTY = 1.0
PEAK_DENSITY_SCALE = 0.85
LOW_TPS_THRESHOLD = 5.0
LOW_TPS_BASE = 2.0
LOW_TPS_SPAN = 22.4
HIGH_TPS_BASE = 19.2
HIGH_TPS_EXPONENT = 1.18
HIGH_TPS_MULT = 0.78
STAMINA_MIN_SECONDS = 110.0
STAMINA_RAMP_SECONDS = 80.0
STAMINA_MAX_BONUS = 0.24
JACK_RATE_MULT = 1.4
JACK_MAX_BONUS = 1.8

# "unranked" song blending numbers
PLAYLEVEL_COMPRESS_START = 45.5
PLAYLEVEL_COMPRESS_MULT = 0.55
SMALL_SCALE_THRESHOLD = 12
SMALL_SCALE_BASE = 20.0
SMALL_SCALE_MULT = 2.2
STATED_LEVEL_WEIGHT = 0.68
PATTERN_LEVEL_WEIGHT = 0.32

# difficulty curve numbers
CURVE_LOW_MAX = 40.0
CURVE_LOW_EXPONENT = 2.1
CURVE_MID_MAX = 45.0
CURVE_MID_BASE = 1.135
CURVE_HIGH_BASE = 1.26

# song length multiplier numbers
LEN_BONUS_START_SEC = 120.0
LEN_MID_END_SEC = 270.0
LEN_MID_SPAN_SEC = 150.0
LEN_MID_MAX_BONUS = 0.25
LEN_LONG_BASE_MULT = 1.25
LEN_LONG_SPAN_SEC = 3330.0
LEN_LONG_MAX_BONUS = 0.75
LEN_MAX_MULT = 2.0

# miss and bad penalty numbers
MISS_FREE_RATIO = 0.13
MISS_PENALTY_MULT = 2.2
MISS_PENALTY_EXPONENT = 1.3
MISS_MIN_MULT = 0.50

# html display font size numbers
FONT_DEFAULT_PX = 17.0
FONT_MIN_PX = 13.0
FONT_SPAN_PX = 11.0
FONT_EXPONENT = 0.85

# chart file reading numbers
DEFAULT_BPM = 130.0
MIN_SAFE_BPM = 1.0
SECONDS_PER_MINUTE = 60.0
BEATS_PER_MEASURE = 4.0
STOP_TICKS_PER_MEASURE = 192.0
MAX_NOTE_GAP_SEC = 7.0
BPM_SHIFT_MIN_DIFF = 10.0
BPM_SHIFT_MIN_RATIO = 1.15
STANDARD_MEASURE_LENGTHS = (0.25, 0.5, 1.0, 2.0, 4.0, 0.1875, 0.375, 0.75, 1.5, 3.0)
METER_TOLERANCE = 0.005
METER_CHANGE_MIN_DIFF = 0.02

# gimmick, long note, wide chord, and tap speed numbers
GIMMICK_SPREAD_MULT = 0.70
GIMMICK_SPREAD_MAX = 1.8
GIMMICK_STOP_WEIGHT = 1.5
GIMMICK_EVENT_MULT = 0.06
GIMMICK_RATE_MULT = 0.08
GIMMICK_SHIFT_MAX = 1.8
GIMMICK_ODD_MULT = 1.2
GIMMICK_CHANGE_MULT = 0.05
GIMMICK_METER_MAX = 1.2
GIMMICK_TOTAL_MAX = 4.5

LN_END_HIT_WEIGHT = 0.75
LN_HELD_STRAIN_MULT = 0.28
LN_RATIO_MULT = 2.2
LN_MULTI_HOLD_MULT = 3.5
LN_MAX_BONUS = 2.8
LN_TICK_STEP_SEC = 0.25
LN_TICK_WEIGHT = 0.55

WIDE_MIN_BUTTON_SPAN = 7
WIDE_MIN_CHORD_NOTES = 4
WIDE_RATE_MULT = 0.65
WIDE_MAX_BONUS = 1.5
FORCED_ONE_HAND_MIN_NOTES = 5  # 5 plus notes force one hand
FORCED_ONE_HAND_WEIGHT = 3.0   # extra weight for 1 hand chord

TAP_WEIGHT_POWER = 0.48
TPS_WINDOW_SEC = 1.0
TPS_P70_INDEX = 0.70
TPS_P90_INDEX = 0.90
TPS_P70_WEIGHT = 0.55
TPS_P90_WEIGHT = 0.45

JACK_MIN_GAP_SEC = 0.02
JACK_MAX_GAP_SEC = 0.16

# multi-table averaging and table adjustment numbers
TABLE_CLOSE_RANGE = 2.0
TABLE_MAX_TAGS_SHOWN = 2
TABLE_PAT_DELTA_MULT = 0.14
TABLE_PAT_DELTA_MAX = 1.2
SPEC_LN_THRESHOLD = 0.6
SPEC_LN_MULT = 0.35
SPEC_GIMMICK_THRESHOLD = 0.5
SPEC_GIMMICK_MULT = 0.30
SPEC_WIDE_THRESHOLD = 0.3
SPEC_WIDE_MULT = 0.35
SPEC_JACK_THRESHOLD = 0.25
SPEC_JACK_MULT = 0.60
SPEC_BONUS_MAX = 1.0

# special folder multipliers
SPECIAL_LN_MULT = 1.35
SPECIAL_GIMMICK_MULT = 1.25

def curve(d):
    # steep curve so harder songs give way more burgers
    if d <= CURVE_LOW_MAX:
        low_ratio = d / CURVE_LOW_MAX
        low_val = low_ratio ** CURVE_LOW_EXPONENT
        return low_val
    if d <= CURVE_MID_MAX:
        mid_steps = d - CURVE_LOW_MAX
        mid_val = CURVE_MID_BASE ** mid_steps
        return mid_val
    mid_cap = CURVE_MID_BASE ** (CURVE_MID_MAX - CURVE_LOW_MAX)
    high_steps = d - CURVE_MID_MAX
    high_growth = CURVE_HIGH_BASE ** high_steps
    high_val = mid_cap * high_growth
    return high_val

# starting curve value at level 45 (400 burgers 90% fc)
NORM_45 = curve(CURVE_MID_MAX)

# player and folder finder

def get_player():
    # find which player folder has the most plays in score.db
    best_dir = DEFAULT_PLAYER_FOLDER
    best_cnt = -1
    pattern = os.path.join(DIR, PLAYER_FOLDER_NAME, "*", SCORE_DB_NAME)
    db_files = glob.glob(pattern)

    for db_path in db_files:
        try:
            conn = sqlite3.connect(db_path)
            cur = conn.cursor()
            cur.execute("SELECT COUNT(*) FROM score")
            row = cur.fetchone()
            cnt = row[0]
            conn.close()

            if cnt > best_cnt:
                best_cnt = cnt
                parent_folder = os.path.dirname(db_path)
                best_dir = os.path.basename(parent_folder)
        except Exception:
            pass

    # build paths to the winning player's folder and config files
    player_dir = os.path.join(DIR, PLAYER_FOLDER_NAME, best_dir)
    display_name = best_dir
    cfg_path = os.path.join(player_dir, PLAYER_CONFIG_NAME)

    # try reading the player's actual display name from config_player.json
    if os.path.exists(cfg_path):
        try:
            cfg_file = open(cfg_path, "r", encoding="utf-8", errors="ignore")
            cfg_data = json.load(cfg_file)
            cfg_file.close()

            if isinstance(cfg_data, dict):
                raw_name = str(cfg_data.get("name", ""))
                clean_name = raw_name.strip()
                if clean_name != "":
                    return best_dir, clean_name
        except Exception:
            pass

    # if not found in json, try reading the name from player.db
    pdb_path = os.path.join(player_dir, PLAYER_DB_NAME)
    if os.path.exists(pdb_path):
        try:
            conn = sqlite3.connect(pdb_path)
            cur = conn.cursor()
            cur.execute("SELECT name FROM player LIMIT 1")
            row = cur.fetchone()
            conn.close()

            if row is not None:
                raw_name = str(row[0])
                clean_name = raw_name.strip()
                if clean_name != "":
                    return best_dir, clean_name
        except Exception:
            pass

    return best_dir, display_name

# difficulty table

def get_diff(sym, lvl, name=""):
    # join symbol and level text to figure out which table type this is
    raw_comb = sym + lvl
    comb = raw_comb.strip()
    lower_name = name.lower()

    is_insane_prefix = comb.startswith(INSANE_PREFIXES)
    is_insane_word = INSANE_KEYWORD in lower_name
    is_insane_kanji = INSANE_KANJI in name
    is_insane = is_insane_prefix or is_insane_word or is_insane_kanji

    is_normal_prefix = comb.startswith(NORMAL_PREFIXES)
    is_normal_word = PMS_KEYWORD in lower_name
    is_normal = is_normal_prefix or is_normal_word

    # pull out only digits and decimal points from the level text
    nums = ""
    for ch in lvl:
        is_digit = ch.isdigit()
        is_dot = (ch == ".")
        if is_digit or is_dot:
            nums = nums + ch

    # handle folders without numbers like P●?, P●◆, P●~, or st?
    if nums == "":
        if is_insane:
            if "?" in lvl:
                return ("est", 48.5, 66.0, "mystery")
            if "◆" in lvl:
                return ("est", 46.8, 63.0, "ln")
            if "~" in lvl or "～" in lvl:
                return ("est", 46.5, 63.0, "soflan")
            return ("est", 46.0, 62.0, "eval")

        if is_normal:
            if "◆" in lvl:
                return ("est", 28.0, 45.5, "ln")
            if "~" in lvl or "～" in lvl:
                return ("est", 26.0, 45.5, "soflan")
            return ("est", 1.0, 45.5, "normal")

        for prefix, lo_val, hi_val, folder_kind in UNNUMBERED_TABLE_RANGES:
            if comb.startswith(prefix):
                return ("est", lo_val, hi_val, folder_kind)

        return None

    # turn the pulled-out digits into a decimal number
    val = float(nums)
    has_plus = "+" in lvl

    # turn insane pop'n levels (P●1 to P●25+) into pop'n scale numbers
    if is_insane:
        plus_add = INSANE_PLUS_OFFSET if has_plus else 0.0
        tier = val + plus_add
        linear_part = INSANE_LINEAR_MULT * tier
        quad_part = INSANE_QUAD_MULT * (tier ** 2)
        insane_level = INSANE_BASE_LEVEL + linear_part + quad_part
        return insane_level

    # turn normal pop'n levels (PLv1 to PLv50+) into pop'n scale numbers
    if is_normal:
        base_level = min(val, NORMAL_MAX_BASE)
        plus_add = NORMAL_PLUS_OFFSET if has_plus else 0.0
        normal_level = base_level + plus_add
        return normal_level

    # turn standard bms tables (★, ★★, sl, st, ▽) into pop'n scale numbers
    for prefix, base_val, step_mult in NUMBERED_TABLE_FORMULAS:
        if comb.startswith(prefix):
            converted_level = base_val + (val * step_mult)
            return converted_level

    return None

# pattern level convert

def calc_pattern_diff(notes, lsec, peak=0.0, p95_tps=0.0, jack_rate=0.0, gimmick_bonus=0.0, ln_bonus=0.0, wide_bonus=0.0):
    # pick the best available taps-per-second speed number
    if p95_tps > 0:
        eff_tps = p95_tps
    elif peak > 0:
        eff_tps = peak * PEAK_DENSITY_SCALE
    elif lsec > 0:
        eff_tps = notes / lsec
    else:
        eff_tps = 0.0

    if eff_tps <= 0:
        return MIN_DIFFICULTY

    # turn taps-per-second into a starting pop'n level number
    if eff_tps < LOW_TPS_THRESHOLD:
        tps_ratio = eff_tps / LOW_TPS_THRESHOLD
        base_diff = LOW_TPS_BASE + (tps_ratio * LOW_TPS_SPAN)
    else:
        tps_curve = (eff_tps ** HIGH_TPS_EXPONENT) * HIGH_TPS_MULT
        base_diff = HIGH_TPS_BASE + tps_curve

    # add a stamina boost for songs longer than 110 seconds
    if lsec > 0:
        over_sec = lsec - STAMINA_MIN_SECONDS
        stam_ratio = over_sec / STAMINA_RAMP_SECONDS
        if stam_ratio < 0.0:
            stam_ratio = 0.0
        if stam_ratio > 1.0:
            stam_ratio = 1.0
        stamina_mult = 1.0 + (STAMINA_MAX_BONUS * stam_ratio)
    else:
        stamina_mult = 1.0

    # cap the fast repeat-hit bonus and add all pattern extras together
    raw_jack_bonus = jack_rate * JACK_RATE_MULT
    jack_bonus = min(raw_jack_bonus, JACK_MAX_BONUS)

    stamina_base = base_diff * stamina_mult
    total_diff = stamina_base + jack_bonus + gimmick_bonus + ln_bonus + wide_bonus
    return total_diff

def est_diff(lvl, notes, lsec, peak=0.0, p95_tps=0.0, jack_rate=0.0, gimmick_bonus=0.0, ln_bonus=0.0, wide_bonus=0.0):
    # get the button-pattern difficulty first
    pat_diff = calc_pattern_diff(notes, lsec, peak, p95_tps, jack_rate, gimmick_bonus, ln_bonus, wide_bonus)

    # mix the song's header level (68%) with button-pattern analysis (32%)
    if lvl and lvl > 0:
        if lvl > PLAYLEVEL_COMPRESS_START:
            # gently tone down header levels above 45.5
            excess_lvl = float(lvl) - PLAYLEVEL_COMPRESS_START
            stated_diff = PLAYLEVEL_COMPRESS_START + (excess_lvl * PLAYLEVEL_COMPRESS_MULT)
        elif lvl > SMALL_SCALE_THRESHOLD:
            stated_diff = float(lvl)
        else:
            # turn 1-12 scale numbers into 1-50 pop'n scale numbers
            stated_diff = SMALL_SCALE_BASE + (lvl * SMALL_SCALE_MULT)

        weighted_stated = stated_diff * STATED_LEVEL_WEIGHT
        weighted_pattern = pat_diff * PATTERN_LEVEL_WEIGHT
        result = weighted_stated + weighted_pattern
    else:
        result = pat_diff

    if result < MIN_DIFFICULTY:
        result = MIN_DIFFICULTY

    return result

# score, display

def fc_mult(acc):
    # full combo bonus from 1.10x at 70% to 1.25x at 90% then 1.40x at 100% acc
    if acc <= FC_ACC_LOW:
        return FC_MULT_LOW

    if acc <= FC_ACC_MID:
        acc_span = FC_ACC_MID - FC_ACC_LOW
        mult_span = FC_MULT_MID - FC_MULT_LOW
        ratio = (acc - FC_ACC_LOW) / acc_span
        return FC_MULT_LOW + (ratio * mult_span)

    if acc >= FC_ACC_HIGH:
        return FC_MULT_HIGH

    acc_span = FC_ACC_HIGH - FC_ACC_MID
    mult_span = FC_MULT_HIGH - FC_MULT_MID
    ratio = (acc - FC_ACC_MID) / acc_span
    return FC_MULT_MID + (ratio * mult_span)

def format_skill_lv(d, short=False):
    # format level number into "lv42.5" or "lv48.0 (●3.2)" if above 45.5
    if d <= PLAYLEVEL_COMPRESS_START:
        return f"lv{d:.1f}"

    # reverse the insane curve math to find the matching P● level
    diff_above_base = d - INSANE_BASE_LEVEL
    discriminant = (INSANE_LINEAR_MULT ** 2) + (4.0 * INSANE_QUAD_MULT * diff_above_base)
    if discriminant < 0.0:
        discriminant = 0.0

    sqrt_val = discriminant ** 0.5
    numerator = (-INSANE_LINEAR_MULT) + sqrt_val
    denominator = 2.0 * INSANE_QUAD_MULT
    insane_tier = numerator / denominator

    if insane_tier < MIN_DIFFICULTY:
        insane_tier = MIN_DIFFICULTY

    if short:
        return f"●{insane_tier:.1f}"
    return f"lv{d:.1f} (●{insane_tier:.1f})"

def len_mult(s):
    # give songs over 2 minutes long up to a 2x burger bonus at 1 hour
    if not s or s <= LEN_BONUS_START_SEC:
        return 1.0

    if s <= LEN_MID_END_SEC:
        extra_sec = s - LEN_BONUS_START_SEC
        mid_ratio = extra_sec / LEN_MID_SPAN_SEC
        mid_mult = 1.0 + (LEN_MID_MAX_BONUS * mid_ratio)
        return mid_mult

    extra_long_sec = s - LEN_MID_END_SEC
    long_ratio = extra_long_sec / LEN_LONG_SPAN_SEC
    raw_long_mult = LEN_LONG_BASE_MULT + (LEN_LONG_MAX_BONUS * long_ratio)
    capped_mult = min(LEN_MAX_MULT, raw_long_mult)
    return capped_mult

def miss_mult(misses, notes):
    # no extra penalty if misses + bads are 13% or less of total notes
    if not notes or notes <= 0:
        return 1.0

    miss_rate = misses / notes
    if miss_rate <= MISS_FREE_RATIO:
        return 1.0

    # lower burger points smoothly down to a 0.50x minimum
    excess_rate = miss_rate - MISS_FREE_RATIO
    penalty_drop = MISS_PENALTY_MULT * (excess_rate ** MISS_PENALTY_EXPONENT)
    final_mult = 1.0 - penalty_drop

    if final_mult < MISS_MIN_MULT:
        final_mult = MISS_MIN_MULT

    return final_mult

def burger_px(val, max_v, min_v):
    # pick html font size between 13px and 24px based on burger points
    if max_v <= min_v:
        return FONT_DEFAULT_PX

    val_span = max_v - min_v
    ratio = (val - min_v) / val_span
    if ratio < 0.0:
        ratio = 0.0
    if ratio > 1.0:
        ratio = 1.0

    scaled_ratio = ratio ** FONT_EXPONENT
    font_px = FONT_MIN_PX + (scaled_ratio * FONT_SPAN_PX)
    return font_px

def resolve_img(cdir, rel):
    # turn a local banner image path into a file:/// web link
    if not rel:
        return ""

    stripped_rel = rel.strip()
    clean_rel = stripped_rel.strip('"')
    candidate_path = os.path.join(cdir, clean_rel)

    if os.path.exists(candidate_path):
        abs_path = os.path.abspath(candidate_path)
        slash_path = abs_path.replace("\\", "/")
        encoded_path = urllib.parse.quote(slash_path)
        file_uri = "file:///" + encoded_path
        return file_uri

    return ""

def is_awkward_meter(mlen):
    # check if a measure length is unusual (not normal 4/4 or 3/4 style timing)
    if mlen <= 0:
        return False

    for std_len in STANDARD_MEASURE_LENGTHS:
        diff = abs(mlen - std_len)
        if diff < METER_TOLERANCE:
            return False

    return True

# bms and pms file reading

def get_chart_info(path, fallback, banner_db=None):
    # make sure the song file exists on disk
    if not path:
        return fallback, "", 0.0, 0.0, 0.0, 0.0, 0.0, 0, 0

    is_abs = os.path.isabs(path)
    full_path = path if is_abs else os.path.join(DIR, path)
    if not os.path.exists(full_path):
        return fallback, "", 0.0, 0.0, 0.0, 0.0, 0.0, 0, 0

    chart_dir = os.path.dirname(full_path)
    banner_uri = resolve_img(chart_dir, banner_db)

    try:
        # read raw file bytes and turn them into readable text
        chart_file = open(full_path, "rb")
        raw_bytes = chart_file.read()
        chart_file.close()

        text = ""
        encodings = ("cp932", "utf-8", "latin-1")
        for enc in encodings:
            try:
                text = raw_bytes.decode(enc)
                break
            except UnicodeDecodeError:
                pass

        # create storage for headers, bpm tables, stops, measure sizes, and events
        bpm = DEFAULT_BPM
        lnobj = ""
        bpm_defs = dict()
        stop_defs = dict()
        meas_lengths = dict()
        events = list()

        lines = text.splitlines()
        for raw_line in lines:
            line = raw_line.strip()
            if not line.startswith("#"):
                continue

            upper_line = line.upper()

            # read banner image, starting bpm, and long-note end tag headers
            if banner_uri == "" and (upper_line.startswith("#BANNER ") or upper_line.startswith("#STAGEFILE ")):
                parts = line.split(None, 1)
                if len(parts) > 1:
                    banner_uri = resolve_img(chart_dir, parts[1])
            elif upper_line.startswith("#BPM "):
                try:
                    bpm_parts = line.split(None, 1)
                    bpm = float(bpm_parts[1])
                except ValueError:
                    pass
            elif upper_line.startswith("#LNOBJ "):
                ln_parts = line.split(None, 1)
                lnobj = ln_parts[1].strip().upper()
            else:
                # look for custom #BPMxx, #STOPxx, and #mmmcc:data lines
                m_bpm = re.match(r"^#BPM([0-9A-Za-z]{2})\s+([0-9.]+)", line, re.I)
                m_stop = re.match(r"^#STOP([0-9A-Za-z]{2})\s+([0-9.]+)", line, re.I)
                m_chan = re.match(r"^#(\d{3})([0-9A-Za-z]{2}):(.+)$", line)

                if m_bpm:
                    bpm_code = m_bpm.group(1).upper()
                    bpm_val = float(m_bpm.group(2))
                    bpm_defs[bpm_code] = bpm_val
                elif m_stop:
                    stop_code = m_stop.group(1).upper()
                    stop_val = float(m_stop.group(2))
                    stop_defs[stop_code] = stop_val
                elif m_chan:
                    meas_num = int(m_chan.group(1))
                    chan_code = m_chan.group(2).upper()
                    chan_data = m_chan.group(3).strip()

                    # channel 02 sets a custom measure length
                    if chan_code == "02":
                        try:
                            meas_lengths[meas_num] = float(chan_data)
                        except ValueError:
                            pass
                        continue

                    # break channel text into 2-letter object codes
                    objs = list()
                    data_len = len(chan_data)
                    for idx in range(0, data_len - 1, 2):
                        pair = chan_data[idx:idx + 2]
                        objs.append(pair.upper())

                    total_objs = len(objs)
                    for obj_idx in range(total_objs):
                        obj_code = objs[obj_idx]
                        if obj_code == "00":
                            continue

                        meas_frac = obj_idx / total_objs
                        first_char = chan_code[0]

                        if chan_code == "03":
                            hex_bpm = int(obj_code, 16)
                            events.append((meas_num, meas_frac, "bpm", hex_bpm))
                        elif chan_code == "08" and obj_code in bpm_defs:
                            events.append((meas_num, meas_frac, "bpm", bpm_defs[obj_code]))
                        elif chan_code == "09" and obj_code in stop_defs:
                            events.append((meas_num, meas_frac, "stop", stop_defs[obj_code]))
                        elif first_char in ("1", "2", "5", "6"):
                            fallback_col = int(chan_code[1], 36) % NUM_PMS_BUTTONS
                            col_idx = PMS_COL.get(chan_code, fallback_col)

                            if lnobj != "" and obj_code == lnobj:
                                ev_kind = "ln_end"
                            elif first_char in ("5", "6"):
                                ev_kind = "ln"
                            else:
                                ev_kind = "tap"

                            events.append((meas_num, meas_frac, ev_kind, col_idx))

        if len(events) == 0:
            return fallback, banner_uri, 0.0, 0.0, 0.0, 0.0, 0.0, 0, 0

        # put all events in time order (handle bpm/stop changes before notes on the same beat)
        events.sort(key=lambda ev: (ev[0] + ev[1], 0 if ev[2] in ("bpm", "stop") else 1))

        # step through every event to calculate exact timestamps in seconds
        cur_beat = 0.0
        cur_time = 0.0
        note_times = list()
        col_times = dict()
        ln_open = dict()
        ln_spans = list()
        hit_events = list()

        bpm_shifts = 0
        stop_count = 0
        active_bpms = [bpm]

        for meas_num, meas_frac, ev_kind, ev_val in events:
            target_beat = 0.0
            for prev_m in range(meas_num):
                prev_len = meas_lengths.get(prev_m, 1.0)
                target_beat = target_beat + (BEATS_PER_MEASURE * prev_len)

            cur_meas_len = meas_lengths.get(meas_num, 1.0)
            target_beat = target_beat + (meas_frac * BEATS_PER_MEASURE * cur_meas_len)

            if target_beat > cur_beat:
                beat_delta = target_beat - cur_beat
                safe_bpm = max(bpm, MIN_SAFE_BPM)
                sec_per_beat = SECONDS_PER_MINUTE / safe_bpm
                cur_time = cur_time + (beat_delta * sec_per_beat)
                cur_beat = target_beat

            if ev_kind == "bpm" and ev_val > 0:
                new_bpm = float(ev_val)
                if len(note_times) > 0:
                    diff_bpm = abs(new_bpm - bpm)
                    high_bpm = max(new_bpm, bpm)
                    low_bpm = max(min(new_bpm, bpm), MIN_SAFE_BPM)
                    ratio_bpm = high_bpm / low_bpm

                    if diff_bpm >= BPM_SHIFT_MIN_DIFF or ratio_bpm >= BPM_SHIFT_MIN_RATIO:
                        bpm_shifts = bpm_shifts + 1
                    active_bpms.append(new_bpm)
                bpm = new_bpm

            elif ev_kind == "stop":
                if len(note_times) > 0 and ev_val > 0:
                    stop_count = stop_count + 1
                safe_bpm = max(bpm, MIN_SAFE_BPM)
                stop_beats = (ev_val / STOP_TICKS_PER_MEASURE) * BEATS_PER_MEASURE
                sec_per_beat = SECONDS_PER_MINUTE / safe_bpm
                cur_time = cur_time + (stop_beats * sec_per_beat)

            elif ev_kind in ("tap", "ln_end", "ln"):
                rounded_t = round(cur_time, 4)
                note_times.append(rounded_t)
                is_ln_start = (ev_kind == "ln") and (ev_val not in ln_open)

                if ev_kind == "tap" or is_ln_start:
                    if ev_kind == "ln":
                        ln_open[ev_val] = rounded_t
                    if ev_val not in col_times:
                        col_times[ev_val] = list()
                    col_times[ev_val].append(rounded_t)
                    hit_events.append((rounded_t, ev_val, 1.0))
                else:
                    start_t = None
                    if ev_kind == "ln_end" and ev_val in col_times and len(col_times[ev_val]) > 0:
                        start_t = col_times[ev_val][-1]
                    elif ev_kind == "ln" and ev_val in ln_open:
                        start_t = ln_open.pop(ev_val)

                    if start_t is not None and rounded_t > start_t:
                        ln_spans.append((start_t, rounded_t, ev_val))
                    hit_events.append((rounded_t, ev_val, LN_END_HIT_WEIGHT))

        if len(note_times) < 2:
            return fallback, banner_uri, 0.0, 0.0, 0.0, 0.0, 0.0, 0, 0

        # measure drain time (capping long silent breaks at 7 seconds)
        note_times.sort()
        active_sec = 0.0
        for idx in range(1, len(note_times)):
            gap_sec = note_times[idx] - note_times[idx - 1]
            capped_gap = min(gap_sec, MAX_NOTE_GAP_SEC)
            active_sec = active_sec + capped_gap

        final_act = active_sec if active_sec > 0 else fallback

        # count unusual time signatures and sudden rhythm changes
        last_ev = events[-1]
        max_meas = last_ev[0]
        odd_measures = 0
        meter_changes = 0
        prev_mlen = 1.0

        for meas_idx in range(max_meas + 1):
            cur_mlen = meas_lengths.get(meas_idx, 1.0)
            if is_awkward_meter(cur_mlen):
                odd_measures = odd_measures + 1
            if meas_idx > 0:
                meter_diff = abs(cur_mlen - prev_mlen)
                if meter_diff >= METER_CHANGE_MIN_DIFF:
                    meter_changes = meter_changes + 1
            prev_mlen = cur_mlen

        # calculate speed change and rhythm gimmick bonus
        min_bpm = max(min(active_bpms), MIN_SAFE_BPM)
        max_bpm = max(active_bpms)
        bpm_spread = max_bpm / min_bpm
        safe_spread = max(bpm_spread, 1.0)

        spread_bonus = min(math.log2(safe_spread) * GIMMICK_SPREAD_MULT, GIMMICK_SPREAD_MAX)
        gimmick_events = bpm_shifts + (stop_count * GIMMICK_STOP_WEIGHT)
        chart_minutes = max(final_act / SECONDS_PER_MINUTE, 0.5)
        gimmick_rate = gimmick_events / chart_minutes

        raw_shift_bonus = (gimmick_events * GIMMICK_EVENT_MULT) + (gimmick_rate * GIMMICK_RATE_MULT)
        shift_bonus = min(raw_shift_bonus, GIMMICK_SHIFT_MAX)

        total_measures = max(max_meas + 1, 1)
        odd_ratio = odd_measures / total_measures
        raw_meter_bonus = (odd_ratio * GIMMICK_ODD_MULT) + (meter_changes * GIMMICK_CHANGE_MULT)
        meter_bonus = min(raw_meter_bonus, GIMMICK_METER_MAX)

        raw_gimmick_total = spread_bonus + shift_bonus + meter_bonus
        gimmick_bonus = min(raw_gimmick_total, GIMMICK_TOTAL_MAX)

        # calculate long-note hold strain and group simultaneous hits by timestamp
        ts_weights = dict()
        ts_cols = dict()
        multi_hold_hits = 0

        for hit_t, col_idx, base_w in hit_events:
            held_count = 0
            for span_start, span_end, _ in ln_spans:
                if span_start < hit_t < span_end:
                    held_count = held_count + 1

            if held_count >= 2:
                multi_hold_hits = multi_hold_hits + 1

            hold_mult = 1.0 + (LN_HELD_STRAIN_MULT * held_count)
            added_w = base_w * hold_mult
            ts_weights[hit_t] = ts_weights.get(hit_t, 0.0) + added_w

            if hit_t not in ts_cols:
                ts_cols[hit_t] = list()
            ts_cols[hit_t].append(col_idx)

        total_notes_safe = max(len(note_times), 1)
        total_hits_safe = max(len(hit_events), 1)
        ln_ratio = (len(ln_spans) * 2.0) / total_notes_safe
        multi_hold_ratio = multi_hold_hits / total_hits_safe

        raw_ln_bonus = (ln_ratio * LN_RATIO_MULT) + (multi_hold_ratio * LN_MULTI_HOLD_MULT)
        ln_bonus = min(raw_ln_bonus, LN_MAX_BONUS)

        # measure wide chords
        wide_chords = 0
        expected_misses = 0
        vfc_allowed_misses = 0

        for hit_t, cols_at_t in ts_cols.items():
            # add active held lns
            active_btns = set(cols_at_t)
            for span_start, span_end, span_col in ln_spans:
                if span_start < hit_t < span_end:
                    active_btns.add(span_col)

            chord_size = len(active_btns)
            if chord_size >= EXPECTED_MISS_MIN_CHORD:
                chord_exp_miss = chord_size - MAX_PLAYABLE_CHORD_NOTES
                expected_misses = expected_misses + chord_exp_miss
                # allot 3 allowed misses on 9 chord and 2 on 8 chord
                vfc_allowed_misses = vfc_allowed_misses + int(chord_exp_miss * VIRTUAL_FC_MISS_RATIO)
                # cap tap weight on 8 and 9 chords
                ts_weights[hit_t] = min(ts_weights[hit_t], float(MAX_PLAYABLE_CHORD_NOTES))
            elif chord_size >= FORCED_ONE_HAND_MIN_NOTES:
                # 5 to 7 notes force one hand
                wide_chords = wide_chords + FORCED_ONE_HAND_WEIGHT
            elif len(cols_at_t) >= 2:
                button_span = max(cols_at_t) - min(cols_at_t)
                is_wide_span = button_span >= WIDE_MIN_BUTTON_SPAN
                is_dense_chord = len(cols_at_t) >= WIDE_MIN_CHORD_NOTES
                if is_wide_span or is_dense_chord:
                    wide_chords = wide_chords + 1

        safe_act = max(final_act, 1.0)
        wide_rate = wide_chords / safe_act
        wide_bonus = min(wide_rate * WIDE_RATE_MULT, WIDE_MAX_BONUS)

        # add hold pressure every 0.25s inside active long notes
        for span_start, span_end, _ in ln_spans:
            tick_t = round(span_start + LN_TICK_STEP_SEC, 4)
            while tick_t < span_end:
                ts_weights[tick_t] = ts_weights.get(tick_t, 0.0) + LN_TICK_WEIGHT
                tick_t = round(tick_t + LN_TICK_STEP_SEC, 4)

        # build sorted list of weighted tap clusters
        tap_clusters = list()
        for tap_t, raw_w in ts_weights.items():
            effective_w = raw_w ** TAP_WEIGHT_POWER
            tap_clusters.append((tap_t, effective_w))
        tap_clusters.sort()

        # slide a 1second window across the song to measure steady tap speed
        win_tps = list()
        right_idx = 0
        cur_win_w = 0.0
        num_clusters = len(tap_clusters)

        for left_idx in range(num_clusters):
            left_time = tap_clusters[left_idx][0]
            while right_idx < num_clusters:
                right_time = tap_clusters[right_idx][0]
                if (right_time - left_time) <= TPS_WINDOW_SEC:
                    cur_win_w = cur_win_w + tap_clusters[right_idx][1]
                    right_idx = right_idx + 1
                else:
                    break

            win_tps.append(cur_win_w)
            cur_win_w = cur_win_w - tap_clusters[left_idx][1]

        win_tps.sort()
        if len(win_tps) > 0:
            idx_70 = int(len(win_tps) * TPS_P70_INDEX)
            idx_90 = int(len(win_tps) * TPS_P90_INDEX)
            p70_val = win_tps[idx_70]
            p90_val = win_tps[idx_90]
            eff_tps = (p70_val * TPS_P70_WEIGHT) + (p90_val * TPS_P90_WEIGHT)
        else:
            eff_tps = 0.0

        # count jack
        jack_count = 0
        for col_list in col_times.values():
            for idx in range(1, len(col_list)):
                hit_gap = col_list[idx] - col_list[idx - 1]
                if JACK_MIN_GAP_SEC < hit_gap < JACK_MAX_GAP_SEC:
                    jack_count = jack_count + 1

        safe_active_for_jack = max(active_sec, 1.0)
        jack_rate = jack_count / safe_active_for_jack

        return final_act, banner_uri, eff_tps, jack_rate, gimmick_bonus, ln_bonus, wide_bonus, expected_misses, vfc_allowed_misses

    except Exception:
        return fallback, banner_uri, 0.0, 0.0, 0.0, 0.0, 0.0, 0, 0

# db and beatoraja table load

def load_static_data():
    # read song details from songdata.db
    meta = dict()
    md5_map = dict()
    sdb_path = os.path.join(DIR, SONG_DB_NAME)

    if os.path.exists(sdb_path):
        conn = sqlite3.connect(sdb_path)
        cur = conn.cursor()
        cur.execute("PRAGMA table_info(song)")
        col_rows = cur.fetchall()

        available_cols = set()
        for row in col_rows:
            col_name = row[1].lower()
            available_cols.add(col_name)

        md5_expr = "md5" if "md5" in available_cols else "NULL"
        len_expr = "length" if "length" in available_cols else "0"
        lvl_expr = "level" if "level" in available_cols else "0"
        pk_expr = "peakdensity" if "peakdensity" in available_cols else "0"
        path_expr = "path" if "path" in available_cols else "NULL"
        ban_expr = "banner" if "banner" in available_cols else "NULL"

        sql_query = (
            f"SELECT sha256,{md5_expr},title,subtitle,notes,"
            f"{len_expr},{lvl_expr},{pk_expr},{path_expr},{ban_expr} FROM song"
        )
        cur.execute(sql_query)
        song_rows = cur.fetchall()

        for sha, md5, title, subtitle, notes, length, lvl, peak, path, banner in song_rows:
            if sha:
                clean_sha = sha.lower()
                if subtitle:
                    full_title = f"{title} {subtitle}".strip()
                else:
                    full_title = title

                if length and length > 1000:
                    len_sec = length / 1000.0
                else:
                    len_sec = length or 0

                safe_notes = notes or 0
                safe_lvl = lvl or 0
                safe_peak = peak or 0.0

                meta[clean_sha] = (full_title, safe_notes, len_sec, safe_lvl, safe_peak, path, banner)
                if md5:
                    md5_map[md5.lower()] = clean_sha

        conn.close()

    # scan all difficulty table files inside the table/ folder
    raw_lv = dict()
    insane_q_tags = dict()
    table_pattern = os.path.join(DIR, TABLE_FOLDER_NAME, "**", "*")
    table_files = glob.glob(table_pattern, recursive=True)

    for fp in table_files:
        is_folder = os.path.isdir(fp)
        is_default = (os.path.basename(fp) == DEFAULT_TABLE_FILE)
        if is_folder or is_default:
            continue

        try:
            tbl_file = open(fp, "rb")
            raw_bytes = tbl_file.read()
            tbl_file.close()

            # unzip compressed json table files if needed
            if raw_bytes[:2] == b"\x1f\x8b":
                raw_bytes = gzip.decompress(raw_bytes)

            decoded_text = raw_bytes.decode("utf-8", errors="ignore")
            data = json.loads(decoded_text)
            if not isinstance(data, dict):
                continue

            sym = str(data.get("symbol", "")).strip()
            name = str(data.get("name", "")).strip()
            entries = list()

            # collect songs from either folder groups or flat data lists
            folders = data.get("folder", list())
            for fld in folders:
                fld_name = fld.get("name", "")
                fld_songs = fld.get("songs", list())
                for song_obj in fld_songs:
                    raw_lvl_str = song_obj.get("level") or fld_name
                    lvl_str = str(raw_lvl_str).strip()
                    entries.append((song_obj, lvl_str))

            flat_data = data.get("data", list())
            for entry_obj in flat_data:
                lvl_str = str(entry_obj.get("level", "")).strip()
                entries.append((entry_obj, lvl_str))

            for entry_obj, lvl_str in entries:
                sha = str(entry_obj.get("sha256", "")).lower().strip()
                if sha == "":
                    md5_val = str(entry_obj.get("md5", "")).lower().strip()
                    sha = md5_map.get(md5_val, "")

                diff_result = get_diff(sym, lvl_str, name)
                if sha != "" and lvl_str != "" and diff_result is not None:
                    has_sym_prefix = (sym != "") and lvl_str.lower().startswith(sym.lower())
                    tag = lvl_str if has_sym_prefix else (sym + lvl_str)

                    is_est_tuple = isinstance(diff_result, tuple) and (diff_result[0] == "est")
                    if is_est_tuple:
                        _, lo_v, hi_v, f_kind = diff_result
                        not_seen = sha not in insane_q_tags
                        if not_seen or lo_v > insane_q_tags[sha][1]:
                            insane_q_tags[sha] = (tag, lo_v, hi_v, f_kind)
                    else:
                        if sha not in raw_lv:
                            raw_lv[sha] = list()
                        raw_lv[sha].append((diff_result, tag))
        except Exception:
            continue

    # when a song is in multiple tables, average ratings within 2.0 of the top rating
    levels = dict()
    for sha, items in raw_lv.items():
        tag_map = dict()
        for num_val, tag_str in items:
            tag_map[tag_str] = num_val

        uniq_items = list(tag_map.items())
        uniq_items.sort(key=lambda pair: pair[1], reverse=True)

        top_entry = uniq_items[0]
        top_num = top_entry[1]
        close_nums = list()

        for tag_str, num_val in uniq_items:
            if (top_num - num_val) <= TABLE_CLOSE_RANGE:
                close_nums.append(num_val)

        avg_num = sum(close_nums) / len(close_nums)

        top_tags = list()
        for tag_str, num_val in uniq_items[:TABLE_MAX_TAGS_SHOWN]:
            top_tags.append(tag_str)

        joined_tags = " / ".join(top_tags)
        levels[sha] = (avg_num, joined_tags)

    return meta, levels, insane_q_tags

# scoreing

def score_chart(sha, clr, epg, lpg, egr, lgr, sn, misses, meta, levels, insane_q_tags, chart_cache=None, good=0):
    # look up song details from songdata.db
    default_meta = (sha[:12], 0, 0, 0, 0.0, None, None)
    title, meta_notes, raw_lsec, in_lvl, peak, cpath, ban = meta.get(sha, default_meta)

    if sn and sn > 0:
        notes = sn
    else:
        notes = meta_notes

    if notes <= 0:
        return None

    # read the song file or chart cache
    if chart_cache is not None:
        if sha not in chart_cache:
            chart_cache[sha] = get_chart_info(cpath, raw_lsec, ban)
        info = chart_cache[sha]
    else:
        info = get_chart_info(cpath, raw_lsec, ban)

    lsec = info[0]
    b_uri = info[1]
    p95_tps = info[2]
    jack_rate = info[3]
    gimmick_bonus = info[4]
    ln_bonus = info[5] if len(info) > 5 else 0.0
    wide_bonus = info[6] if len(info) > 6 else 0.0
    expected_misses = info[7] if len(info) > 7 else 0
    vfc_allowed_misses = info[8] if len(info) > 8 else 0

    hdr_tag = str(in_lvl) if in_lvl else ""
    stated = f"lv{hdr_tag}" if hdr_tag != "" else "--"

    # case 1: song is in a numbered difficulty table
    if sha in levels:
        tbl_diff, raw_lbl = levels[sha]
        pat_d = calc_pattern_diff(notes, lsec, peak, p95_tps, jack_rate, gimmick_bonus, ln_bonus, wide_bonus)

        # nudge slightly when tap speed differs from the table rating
        raw_pat_delta = (pat_d - tbl_diff) * TABLE_PAT_DELTA_MULT
        if raw_pat_delta > TABLE_PAT_DELTA_MAX:
            pat_delta = TABLE_PAT_DELTA_MAX
        elif raw_pat_delta < -TABLE_PAT_DELTA_MAX:
            pat_delta = -TABLE_PAT_DELTA_MAX
        else:
            pat_delta = raw_pat_delta

        # reward heavy holds, speed changes, wide, jacks
        ln_part = max(0.0, ln_bonus - SPEC_LN_THRESHOLD) * SPEC_LN_MULT
        gim_part = max(0.0, gimmick_bonus - SPEC_GIMMICK_THRESHOLD) * SPEC_GIMMICK_MULT
        wide_part = max(0.0, wide_bonus - SPEC_WIDE_THRESHOLD) * SPEC_WIDE_MULT
        jack_part = max(0.0, jack_rate - SPEC_JACK_THRESHOLD) * SPEC_JACK_MULT

        raw_spec_bonus = ln_part + gim_part + wide_part + jack_part
        spec_bonus = min(raw_spec_bonus, SPEC_BONUS_MAX)

        diff = tbl_diff + pat_delta + spec_bonus
        if diff < MIN_DIFFICULTY:
            diff = MIN_DIFFICULTY

        extra_hdr = (" | " + hdr_tag) if hdr_tag != "" else ""
        lbl = f"{raw_lbl} -> {diff:.1f}{extra_hdr}"
        term_diff = f"{raw_lbl} -> {diff:.1f}"
        is_est = False

    # case 2: song is in a special unnumbered folder (P●◆, P●~, P●?, PLv?, etc.)
    elif sha in insane_q_tags:
        q_info = insane_q_tags[sha]
        if isinstance(q_info, tuple) and len(q_info) == 4:
            q_lbl, lo_v, hi_v, f_kind = q_info
        elif isinstance(q_info, tuple):
            q_lbl, lo_v, hi_v = q_info
            f_kind = "mystery"
        else:
            q_lbl = q_info
            lo_v = 48.5
            hi_v = 66.0
            f_kind = "mystery"

        eff_ln = (ln_bonus * SPECIAL_LN_MULT) if f_kind == "ln" else ln_bonus
        eff_gim = (gimmick_bonus * SPECIAL_GIMMICK_MULT) if f_kind == "soflan" else gimmick_bonus

        if hi_v <= PLAYLEVEL_COMPRESS_START:
            diff = est_diff(in_lvl, notes, lsec, peak, p95_tps, jack_rate, eff_gim, eff_ln, wide_bonus)
        else:
            diff = calc_pattern_diff(notes, lsec, peak, p95_tps, jack_rate, eff_gim, eff_ln, wide_bonus)

        if diff < lo_v:
            diff = lo_v

        extra_hdr = (" | " + hdr_tag) if hdr_tag != "" else ""
        lbl = f"{q_lbl} ({diff:.1f}{extra_hdr})"
        term_diff = f"{q_lbl} ({diff:.1f})"
        is_est = True

    # case 3: song not found in any difficulty table
    else:
        diff = est_diff(in_lvl, notes, lsec, peak, p95_tps, jack_rate, gimmick_bonus, ln_bonus, wide_bonus)
        if hdr_tag != "":
            lbl = f"~lv{diff:.1f} ...stated {hdr_tag}"
        else:
            lbl = f"~lv{diff:.1f}"
        term_diff = f"~lv{diff:.1f}"
        is_est = True

    # count unplayed notes from early quits as misses
    judged_notes = (epg or 0) + (lpg or 0) + (egr or 0) + (lgr or 0) + (good or 0) + (misses or 0)
    unplayed_notes = max(0, notes - judged_notes)
    raw_misses = (misses or 0) + unplayed_notes

    # subtract expected misses from 8 and 9 chords
    m_cnt = max(0, raw_misses - expected_misses)
    reachable_notes = max(1, notes - expected_misses)

    # calculate accuracy percentage, clear bonus, skill level, and final burger points
    pg_points = (epg + lpg) * 2
    gr_points = egr + lgr
    ex_score = pg_points + gr_points
    max_ex_score = reachable_notes * 2
    acc = min(1.0, ex_score / max_ex_score)

    # virtual fc on any lamp when misses stay within 3 per 9 chord
    is_virtual_fc = (clr >= 1) and (vfc_allowed_misses > 0) and (raw_misses <= vfc_allowed_misses)

    if clr == 8 or is_virtual_fc:
        raw_clear_mult = fc_mult(acc)
    else:
        raw_clear_mult = CLEAR_MULT.get(clr, DEFAULT_CLEAR_MULT)

    c_mult = raw_clear_mult / CLEAR_DIVISOR

    acc_ratio = acc / BASE_ACCURACY
    plv = diff * (acc_ratio ** SKILL_ACC_EXPONENT) * (c_mult ** SKILL_CLEAR_EXPONENT)

    diff_factor = curve(diff) / NORM_45
    acc_factor = acc_ratio ** ACCURACY_EXPONENT
    len_factor = len_mult(lsec)
    miss_factor = miss_mult(m_cnt, reachable_notes)

    val = BASE_BURGER_SCORE * diff_factor * acc_factor * c_mult * len_factor * miss_factor

    # format play time as M:SS
    if lsec > 0:
        mins = int(lsec // SECONDS_PER_MINUTE)
        secs = int(lsec % SECONDS_PER_MINUTE)
        lstr = f"{mins}:{secs:02d}"
    else:
        lstr = "--:--"

    acc_pct = acc * 100.0
    return (val, lbl, clr, acc_pct, lstr, title, plv, b_uri, diff, lsec, is_est, m_cnt, term_diff, stated, sha, is_virtual_fc)

# player score db read

def evaluate_scores(score_db, meta, levels, insane_q_tags, chart_cache=None):
    # open score.db
    plays = list()
    recent_sha = None
    recent_play = None
    recent_date = -1

    db_uri = f"file:{score_db}?mode=ro"
    conn = sqlite3.connect(db_uri, uri=True)
    cur = conn.cursor()
    cur.execute("PRAGMA table_info(score)")
    score_col_rows = cur.fetchall()

    scols = set()
    for row in score_col_rows:
        col_name = row[1].lower()
        scols.add(col_name)

    date_col = "date" if "date" in scols else "rowid"

    # build sql text to add together all available bad and poor columns
    mb_cols = list()
    for col_name in ("ebd", "lbd", "epr", "lpr"):
        if col_name in scols:
            mb_cols.append(col_name)

    if len(mb_cols) > 0:
        coalesce_parts = list()
        for col_name in mb_cols:
            coalesce_parts.append(f"COALESCE({col_name},0)")
        miss_bad_expr = "+".join(coalesce_parts)
    else:
        miss_bad_expr = "0"

    # fetch good counts to detect unplayed notes on early quits
    has_good_cols = ("egd" in scols) and ("lgd" in scols)
    good_expr = "COALESCE(egd,0)+COALESCE(lgd,0)" if has_good_cols else "0"

    sql_query = f"SELECT sha256,clear,epg,lpg,egr,lgr,{good_expr},notes,{miss_bad_expr},{date_col} FROM score WHERE clear>=1"
    cur.execute(sql_query)
    score_rows = cur.fetchall()

    # score every played song and find your most recent play
    for sha, clr, epg, lpg, egr, lgr, good, sn, misses, dt in score_rows:
        clean_sha = sha.lower()
        scored = score_chart(clean_sha, clr, epg, lpg, egr, lgr, sn, misses, meta, levels, insane_q_tags, chart_cache, good)
        if scored is None:
            continue

        plays.append(scored)
        play_date = dt or 0
        if play_date >= recent_date:
            recent_date = play_date
            recent_sha = clean_sha
            recent_play = (scored[0], scored[12], scored[5])

    conn.close()

    # sort all plays from highest burger points to lowest
    plays.sort(key=lambda item: item[0], reverse=True)
    top_plays = plays[:TOP_N]

    # apply rank decay (0.95^rank) across your top 200 plays
    total_burgers = 0.0
    skill_sum = 0.0
    weight_sum = 0.0
    num_top = len(top_plays)

    for rank_idx in range(num_top):
        play_entry = top_plays[rank_idx]
        play_burgers = play_entry[0]
        play_plv = play_entry[6]

        rank_weight = DECAY ** rank_idx
        total_burgers = total_burgers + (play_burgers * rank_weight)
        skill_sum = skill_sum + (play_plv * rank_weight)
        weight_sum = weight_sum + rank_weight

    avg_skill = (skill_sum / weight_sum) if weight_sum > 0 else 0.0

    return plays, top_plays, total_burgers, avg_skill, recent_sha, recent_play
