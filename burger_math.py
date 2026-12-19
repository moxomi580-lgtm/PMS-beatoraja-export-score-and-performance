import sqlite3
import json
import gzip
import glob
import os
import re
import urllib.parse
import math

# folder where this script sits
DIR = os.path.dirname(os.path.abspath(__file__))

# basic settings for the math
DECAY = 0.95       # each lower score counts 5% less
TOP_N = 200        # only count your best 200 plays
SHOW_N = 20        # show top 20 plays in console
UNIT = "🍔"        # icon shown next to score numbers

# base clear multipliers (fc changes with accuracy later)
BASE_CLEAR_MULT = {
    1: 1.00, 2: 1.00, 3: 1.00, 4: 1.00, 5: 1.00,
    6: 1.00, 7: 1.00, 8: 1.25, 9: 1.325, 10: 1.40
}

# 2-letter tags for console text
FC_TAG = {8: "FC", 9: "PF", 10: "MX"}

# full lamp names for the web table
LAMPS = {
    1: "FAIL", 2: "A-EZ", 3: "L-AS", 4: "EASY", 5: "NORM",
    6: "HARD", 7: "EX-H", 8: "FC", 9: "PERF", 10: "MAX"
}

# maps chart channels to the 9 buttons (0 to 8)
PMS_COL = {
    "11": 0, "12": 1, "13": 2, "14": 3, "15": 4,
    "18": 5, "19": 6, "16": 7, "17": 8,
    "22": 5, "23": 6, "24": 7, "25": 8,
    "51": 0, "52": 1, "53": 2, "54": 3, "55": 4,
    "58": 5, "59": 6, "56": 7, "57": 8,
    "62": 5, "63": 6, "64": 7, "65": 8
}

# color (black, gold, and white)
THEME = {
    "bg_main": "#000000",          # main page and overlay background
    "bg_panel": "#0a0a0a",         # primary panel, table cell, and button fill
    "bg_panel_alt": "#14120a",     # alternating column and subheader fill
    "bg_hover": "#2b240c",         # row highlight when hovering with mouse
    "bg_btn_hover": "#241e09",     # button highlight when hovering
    "bg_header_hover": "#362d0f",  # column header highlight when hovering
    "border_main": "#ffd700",      # outer borders and main outlines
    "border_subtle": "#3d3310",    # inner grid lines
    "text_primary": "#ffd700",     # main headings, totals, and active labels
    "text_secondary": "#ffffff",   # standard body text and secondary labels
    "text_hover": "#fff5cc",       # bright text when hovering over a row
    "text_estimated": "#ffae00",   # text color for unranked/estimated levels
    "text_muted": "#8a7938",       # dimmed text for empty unweighted slots
    "danger_fg": "#ffffff",        # close button text on hover
    "danger_bg": "#7f1d1d"         # close button fill on hover
}


def get_player():
    # find the player folder with the most saved scores
    best_dir = "player1"
    best_cnt = -1
    pattern = os.path.join(DIR, "player", "*", "score.db")
    for db in glob.glob(pattern):
        try:
            conn = sqlite3.connect(db)
            cur = conn.cursor()
            cur.execute("SELECT COUNT(*) FROM score")
            row = cur.fetchone()
            cnt = row[0]
            conn.close()
            if cnt > best_cnt:
                best_cnt = cnt
                best_dir = os.path.basename(os.path.dirname(db))
        except Exception:
            pass

    # check config_player.json for the player name
    p_dir = os.path.join(DIR, "player", best_dir)
    name = best_dir
    cfg_path = os.path.join(p_dir, "config_player.json")
    if os.path.exists(cfg_path):
        try:
            f = open(cfg_path, "r", encoding="utf-8", errors="ignore")
            data = json.load(f)
            f.close()
            if isinstance(data, dict):
                raw_name = str(data.get("name", "")).strip()
                if raw_name != "":
                    return best_dir, raw_name
        except Exception:
            pass

    # check player.db if json had no name
    pdb_path = os.path.join(p_dir, "player.db")
    if os.path.exists(pdb_path):
        try:
            conn = sqlite3.connect(pdb_path)
            cur = conn.cursor()
            cur.execute("SELECT name FROM player LIMIT 1")
            row = cur.fetchone()
            conn.close()
            if row is not None:
                raw_name = str(row[0]).strip()
                if raw_name != "":
                    return best_dir, raw_name
        except Exception:
            pass

    return best_dir, name

def get_diff(sym, lvl, name=""):
    # turn table level text into a real number
    comb = (sym + lvl).strip()
    is_insane = comb.startswith(("●", "発狂", "P●", "p●")) or "insane" in name.lower() or "発狂" in name
    is_normal = comb.startswith(("lv", "Lv", "LV", "Ｌｖ", "○", "PLv", "Plv")) or "pms" in name.lower()

    nums = ""
    for c in lvl:
        if c.isdigit() or c == ".":
            nums = nums + c

    # handle special folders with no numbers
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

        unnum_prefixes = (
            ("★★", 49.0, 65.0, "bms"),
            ("★", 42.0, 58.0, "bms"),
            ("st", 47.5, 62.0, "bms"),
            ("sl", 42.0, 52.0, "bms"),
            ("▽", 25.0, 46.0, "bms")
        )
        for p, lo, hi, kind in unnum_prefixes:
            if comb.startswith(p):
                return ("est", lo, hi, kind)
        return None

    val = float(nums)
    has_plus = "+" in lvl

    if is_insane:
        t = val + (0.4 if has_plus else 0.0)
        return 45.2 + 0.60 * t + 0.011 * (t ** 2)

    if is_normal:
        base = min(val, 50.0)
        return base + (0.25 if has_plus else 0.0)

    prefixes = (
        ("★★", 49.0, 0.40),
        ("★", 42.0, 0.45),
        ("st", 47.5, 0.50),
        ("sl", 42.0, 0.45),
        ("▽", 25.0, 1.40)
    )
    for p, b, m in prefixes:
        if comb.startswith(p):
            return b + val * m

    return None

def calc_pattern_diff(notes, lsec, peak=0.0, p95_tps=0.0, jack_rate=0.0, gimmick_bonus=0.0, ln_bonus=0.0, wide_bonus=0.0):
    # guess how hard the notes are to hit
    if p95_tps > 0:
        eff = p95_tps
    elif peak > 0:
        eff = peak * 0.85
    elif lsec > 0:
        eff = notes / lsec
    else:
        eff = 0.0

    if eff <= 0:
        return 1.0

    if eff < 5.0:
        base = 2.0 + (eff / 5.0) * 22.4
    else:
        base = 19.2 + (eff ** 1.18) * 0.78

    if lsec > 0:
        ratio = (lsec - 110.0) / 80.0
        if ratio < 0.0:
            ratio = 0.0
        if ratio > 1.0:
            ratio = 1.0
        stam = 1.0 + 0.24 * ratio
    else:
        stam = 1.0

    jack_bonus = min(jack_rate * 1.4, 1.8)
    return (base * stam) + jack_bonus + gimmick_bonus + ln_bonus + wide_bonus

def est_diff(lvl, notes, lsec, peak=0.0, p95_tps=0.0, jack_rate=0.0, gimmick_bonus=0.0, ln_bonus=0.0, wide_bonus=0.0):
    # mix the chart header level with our speed guess
    pat = calc_pattern_diff(notes, lsec, peak, p95_tps, jack_rate, gimmick_bonus, ln_bonus, wide_bonus)
    if lvl and lvl > 0:
        if lvl > 12:
            ld = float(lvl)
        else:
            ld = 20.0 + lvl * 2.2
        result = (ld * 0.68) + (pat * 0.32)
    else:
        result = pat

    if result < 1.0:
        result = 1.0
    if result > 58.0:
        result = 58.0
    return result

def format_skill_lv(d, short=False):
    # turn a number into text like lv42.5 or lv48.0 (●3.2)
    if d <= 45.5:
        return f"lv{d:.1f}"
    inside = 0.36 + 0.044 * (d - 45.2)
    if inside < 0.0:
        inside = 0.0
    t = (-0.60 + (inside ** 0.5)) / 0.022
    if t < 1.0:
        t = 1.0
    if short:
        return f"●{t:.1f}"
    return f"lv{d:.1f} (●{t:.1f})"

def curve(d):
    # curve so harder songs give way more burgers
    if d <= 40.0:
        return (d / 40.0) ** 2.1
    if d <= 45.0:
        return 1.135 ** (d - 40.0)
    return (1.135 ** 5.0) * (1.26 ** (d - 45.0))

# baseline curve value at level 45
NORM_45 = curve(45.0)

def len_mult(s):
    # give extra burgers if the song is over 2 minutes
    if not s or s <= 120:
        return 1.0
    if s <= 270:
        return 1.0 + 0.25 * ((s - 120) / 150.0)
    val = 1.25 + 0.75 * ((s - 270) / 3330.0)
    return min(2.0, val)

def miss_mult(misses, notes):
    # cut burgers if misses go over 13% of total notes
    if not notes or notes <= 0:
        return 1.0
    rate = misses / notes
    if rate <= 0.13:
        return 1.0
    penalty = 1.0 - 2.2 * ((rate - 0.13) ** 1.3)
    if penalty < 0.50:
        return 0.50
    return penalty

def get_clear_mult(clr, acc, is_vfc=False):
    # scale fc bonus with accuracy; 100%+ v-fc matches true max (1.40x)
    eff_clr = 8 if (is_vfc and clr < 8) else clr
    if eff_clr == 10:
        return 1.40
    if eff_clr == 9:
        return 1.325
    if eff_clr == 8:
        if is_vfc and acc >= 1.0:
            return 1.40
        clamped_acc = min(max(acc, 0.70), 1.00)
        return 1.25 + (clamped_acc - 0.90) * 0.75
    return BASE_CLEAR_MULT.get(eff_clr, 1.0)

def burger_px(val, max_v, min_v):
    # make bigger burger numbers use a bigger font size
    if max_v <= min_v:
        return 17.0
    ratio = (val - min_v) / (max_v - min_v)
    if ratio < 0.0:
        ratio = 0.0
    if ratio > 1.0:
        ratio = 1.0
    return 13.0 + (ratio ** 0.85) * 11.0

def resolve_img(cdir, rel):
    # turn a local image path into a browser file url
    if not rel:
        return ""
    clean = rel.strip().strip('"')
    cand = os.path.join(cdir, clean)
    if os.path.exists(cand):
        full = os.path.abspath(cand).replace("\\", "/")
        return "file:///" + urllib.parse.quote(full)
    return ""

def is_awkward_meter(mlen):
    # check if a measure uses a weird time signature
    if mlen <= 0:
        return False
    standard_lengths = (
        0.25, 0.5, 1.0, 2.0, 4.0,
        0.1875, 0.375, 0.75, 1.5, 3.0
    )
    for std in standard_lengths:
        if abs(mlen - std) < 0.005:
            return False
    return True

def get_chart_info(path, fallback, banner_db=None):
    # read the .bms/.pms file to get song length, speed, and hard chords
    if not path:
        return fallback, "", 0.0, 0.0, 0.0, 0.0, 0.0, 0

    fp = path if os.path.isabs(path) else os.path.join(DIR, path)
    if not os.path.exists(fp):
        return fallback, "", 0.0, 0.0, 0.0, 0.0, 0.0, 0

    cdir = os.path.dirname(fp)
    b_uri = resolve_img(cdir, banner_db)

    try:
        f = open(fp, "rb")
        raw = f.read()
        f.close()

        text = ""
        for enc in ("cp932", "utf-8", "latin-1"):
            try:
                text = raw.decode(enc)
                break
            except UnicodeDecodeError:
                pass

        bpm = 130.0
        lnobj = ""
        b_defs = dict()
        s_defs = dict()
        m_len = dict()
        evs = list()

        for ln in text.splitlines():
            ln = ln.strip()
            if not ln.startswith("#"):
                continue
            up = ln.upper()

            if b_uri == "" and (up.startswith("#BANNER ") or up.startswith("#STAGEFILE ")):
                parts = ln.split(None, 1)
                if len(parts) > 1:
                    b_uri = resolve_img(cdir, parts[1])
            elif up.startswith("#BPM "):
                try:
                    bpm = float(ln.split(None, 1)[1])
                except ValueError:
                    pass
            elif up.startswith("#LNOBJ "):
                lnobj = ln.split(None, 1)[1].strip().upper()
            else:
                m_bpm = re.match(r"^#BPM([0-9A-Za-z]{2})\s+([0-9.]+)", ln, re.I)
                m_stop = re.match(r"^#STOP([0-9A-Za-z]{2})\s+([0-9.]+)", ln, re.I)
                m_chan = re.match(r"^#(\d{3})([0-9A-Za-z]{2}):(.+)$", ln)

                if m_bpm:
                    b_defs[m_bpm.group(1).upper()] = float(m_bpm.group(2))
                elif m_stop:
                    s_defs[m_stop.group(1).upper()] = float(m_stop.group(2))
                elif m_chan:
                    meas = int(m_chan.group(1))
                    ch = m_chan.group(2).upper()
                    data = m_chan.group(3).strip()

                    if ch == "02":
                        try:
                            m_len[meas] = float(data)
                        except ValueError:
                            pass
                        continue

                    objs = list()
                    for i in range(0, len(data) - 1, 2):
                        objs.append(data[i:i+2].upper())

                    total_objs = len(objs)
                    for idx, obj in enumerate(objs):
                        if obj == "00":
                            continue
                        frac = idx / total_objs
                        if ch == "03":
                            evs.append((meas, frac, "bpm", int(obj, 16)))
                        elif ch == "08" and obj in b_defs:
                            evs.append((meas, frac, "bpm", b_defs[obj]))
                        elif ch == "09" and obj in s_defs:
                            evs.append((meas, frac, "stop", s_defs[obj]))
                        elif ch[0] in ("1", "2", "5", "6"):
                            col = PMS_COL.get(ch, int(ch[1], 36) % 9)
                            if lnobj != "" and obj == lnobj:
                                kind = "ln_end"
                            elif ch[0] in ("5", "6"):
                                kind = "ln"
                            else:
                                kind = "tap"
                            evs.append((meas, frac, kind, col))

        if len(evs) == 0:
            return fallback, b_uri, 0.0, 0.0, 0.0, 0.0, 0.0, 0

        evs.sort(key=lambda e: (e[0] + e[1], 0 if e[2] in ("bpm", "stop") else 1))

        beat = 0.0
        t = 0.0
        notes = list()
        col_times = dict()
        ln_open = dict()
        ln_spans = list()
        hit_events = list()

        bpm_shifts = 0
        stop_count = 0
        active_bpms = [bpm]

        # walk through every note and bpm change in time order
        for meas, frac, kind, val in evs:
            tb = 0.0
            for m in range(meas):
                tb = tb + 4.0 * m_len.get(m, 1.0)
            tb = tb + frac * 4.0 * m_len.get(meas, 1.0)

            if tb > beat:
                safe_bpm = max(bpm, 1.0)
                t = t + (tb - beat) * (60.0 / safe_bpm)
                beat = tb

            if kind == "bpm" and val > 0:
                new_bpm = float(val)
                if len(notes) > 0:
                    diff_bpm = abs(new_bpm - bpm)
                    ratio_bpm = max(new_bpm, bpm) / max(min(new_bpm, bpm), 1.0)
                    if diff_bpm >= 10.0 or ratio_bpm >= 1.15:
                        bpm_shifts = bpm_shifts + 1
                    active_bpms.append(new_bpm)
                bpm = new_bpm
            elif kind == "stop":
                if len(notes) > 0 and val > 0:
                    stop_count = stop_count + 1
                safe_bpm = max(bpm, 1.0)
                t = t + (val / 192.0) * 4.0 * (60.0 / safe_bpm)
            elif kind in ("tap", "ln_end", "ln"):
                rt = round(t, 4)
                notes.append(rt)
                if kind == "tap" or (kind == "ln" and val not in ln_open):
                    if kind == "ln":
                        ln_open[val] = rt
                    if val not in col_times:
                        col_times[val] = list()
                    col_times[val].append(rt)
                    hit_events.append((rt, val, 1.0))
                else:
                    st = None
                    if kind == "ln_end" and val in col_times and len(col_times[val]) > 0:
                        st = col_times[val][-1]
                    elif kind == "ln" and val in ln_open:
                        st = ln_open.pop(val)
                    if st is not None and rt > st:
                        ln_spans.append((st, rt))
                    hit_events.append((rt, val, 0.75))

        if len(notes) < 2:
            return fallback, b_uri, 0.0, 0.0, 0.0, 0.0, 0.0, 0

        # measure active play time without long empty breaks
        notes.sort()
        act = 0.0
        for i in range(1, len(notes)):
            dt = notes[i] - notes[i - 1]
            act = act + min(dt, 7.0)

        final_act = act if act > 0 else fallback

        # check for bpm jumps, stops, and weird meters
        last_ev = evs[-1]
        max_meas = last_ev[0]
        odd_measures = 0
        meter_changes = 0
        prev_mlen = 1.0
        for m in range(max_meas + 1):
            cur_mlen = m_len.get(m, 1.0)
            if is_awkward_meter(cur_mlen):
                odd_measures = odd_measures + 1
            if m > 0 and abs(cur_mlen - prev_mlen) >= 0.02:
                meter_changes = meter_changes + 1
            prev_mlen = cur_mlen

        min_bpm = max(min(active_bpms), 1.0)
        max_bpm = max(active_bpms)
        bpm_spread = max_bpm / min_bpm

        spread_bonus = min(math.log2(max(bpm_spread, 1.0)) * 0.70, 1.8)
        gimmick_events = bpm_shifts + (stop_count * 1.5)
        gimmick_rate = gimmick_events / max(final_act / 60.0, 0.5)
        shift_bonus = min((gimmick_events * 0.06) + (gimmick_rate * 0.08), 1.8)
        odd_ratio = odd_measures / max(max_meas + 1, 1)
        meter_bonus = min((odd_ratio * 1.2) + (meter_changes * 0.05), 1.2)
        gimmick_bonus = min(spread_bonus + shift_bonus + meter_bonus, 4.5)

        # group notes that land at the exact same timestamp
        ts_w = dict()
        ts_cols = dict()
        multi_hold_hits = 0
        for rt, col, w in hit_events:
            held = 0
            for s, e in ln_spans:
                if s < rt < e:
                    held = held + 1
            if held >= 2:
                multi_hold_hits = multi_hold_hits + 1
            add_w = w * (1.0 + 0.28 * held)
            ts_w[rt] = ts_w.get(rt, 0.0) + add_w
            if rt not in ts_cols:
                ts_cols[rt] = list()
            ts_cols[rt].append(col)

        ln_ratio = (len(ln_spans) * 2.0) / max(len(notes), 1)
        multi_hold_ratio = multi_hold_hits / max(len(hit_events), 1)
        ln_bonus = min((ln_ratio * 2.2) + (multi_hold_ratio * 3.5), 2.8)

        # find 9-chords and 8-chords
        wide_chords = 0
        nine_chord_notes = 0
        eight_chords = list()

        for rt, cols_at_t in ts_cols.items():
            uniq_cols = set(cols_at_t)
            num_cols = len(uniq_cols)
            if num_cols >= 9:
                nine_chord_notes = nine_chord_notes + num_cols
            elif num_cols == 8:
                missing_col = (set(range(9)) - uniq_cols).pop()
                eight_chords.append((rt, missing_col))

            if len(cols_at_t) >= 2:
                span = max(cols_at_t) - min(cols_at_t)
                if span >= 7 or len(cols_at_t) >= 4:
                    wide_chords = wide_chords + 1

        # count 8-chords that force 5 notes on one hand or repeat super fast
        eight_chords.sort()
        imp_eight_notes = 0
        for idx, (rt, missing_col) in enumerate(eight_chords):
            is_five_span = (missing_col == 0 or missing_col == 8)
            prev_gap = (rt - eight_chords[idx - 1][0]) if idx > 0 else 999.0
            next_gap = (eight_chords[idx + 1][0] - rt) if idx + 1 < len(eight_chords) else 999.0
            is_fast_jack = (prev_gap <= 0.16 or next_gap <= 0.16)
            if is_five_span or is_fast_jack:
                imp_eight_notes = imp_eight_notes + 8

        # total misses forgiven for virtual fc
        expected_miss = int(round((nine_chord_notes * 0.35) + (imp_eight_notes * 0.25)))

        wide_rate = wide_chords / max(final_act, 1.0)
        wide_bonus = min(wide_rate * 0.65, 1.5)

        for s, e in ln_spans:
            cur = round(s + 0.25, 4)
            while cur < e:
                ts_w[cur] = ts_w.get(cur, 0.0) + 0.55
                cur = round(cur + 0.25, 4)

        taps = list()
        for ts, w in ts_w.items():
            taps.append((ts, w ** 0.48))
        taps.sort()

        win_tps = list()
        j = 0
        cur_w = 0.0
        for i in range(len(taps)):
            while j < len(taps) and taps[j][0] - taps[i][0] <= 1.0:
                cur_w = cur_w + taps[j][1]
                j = j + 1
            win_tps.append(cur_w)
            cur_w = cur_w - taps[i][1]

        win_tps.sort()
        if len(win_tps) > 0:
            p70 = win_tps[int(len(win_tps) * 0.70)]
            p90 = win_tps[int(len(win_tps) * 0.90)]
            eff_tps = (p70 * 0.55) + (p90 * 0.45)
        else:
            eff_tps = 0.0

        jacks = 0
        for ts in col_times.values():
            for i in range(1, len(ts)):
                gap = ts[i] - ts[i - 1]
                if 0.02 < gap < 0.16:
                    jacks = jacks + 1

        jack_rate = jacks / max(act, 1.0)
        return final_act, b_uri, eff_tps, jack_rate, gimmick_bonus, ln_bonus, wide_bonus, expected_miss

    except Exception:
        return fallback, b_uri, 0.0, 0.0, 0.0, 0.0, 0.0, 0

def load_static_data():
    # load song info from songdata.db and levels from the table folder
    meta = dict()
    md5_map = dict()
    sdb = os.path.join(DIR, "songdata.db")
    if os.path.exists(sdb):
        conn = sqlite3.connect(sdb)
        cur = conn.cursor()
        cur.execute("PRAGMA table_info(song)")
        cols = set()
        for r in cur.fetchall():
            cols.add(r[1].lower())

        q = (
            f"SELECT sha256,{'md5' if 'md5' in cols else 'NULL'},title,subtitle,notes,"
            f"{'length' if 'length' in cols else '0'},{'level' if 'level' in cols else '0'},"
            f"{'peakdensity' if 'peakdensity' in cols else '0'},{'path' if 'path' in cols else 'NULL'},"
            f"{'banner' if 'banner' in cols else 'NULL'} FROM song"
        )
        cur.execute(q)
        for sha, md5, t, sub, n, l, lvl, pk, path, ban in cur.fetchall():
            if sha:
                s = sha.lower()
                full_title = f"{t} {sub}".strip() if sub else t
                l_sec = (l / 1000.0) if (l and l > 1000) else (l or 0)
                meta[s] = (full_title, n or 0, l_sec, lvl or 0, pk or 0.0, path, ban)
                if md5:
                    md5_map[md5.lower()] = s
        conn.close()

    # read all table files inside table/
    raw_lv = dict()
    insane_q_tags = dict()
    table_pattern = os.path.join(DIR, "table", "**", "*")
    for fp in glob.glob(table_pattern, recursive=True):
        if os.path.isdir(fp) or os.path.basename(fp) == "default.json":
            continue
        try:
            f = open(fp, "rb")
            raw = f.read()
            f.close()
            if raw[:2] == b"\x1f\x8b":
                raw = gzip.decompress(raw)
            data = json.loads(raw.decode("utf-8", errors="ignore"))
            if not isinstance(data, dict):
                continue

            sym = str(data.get("symbol", "")).strip()
            name = str(data.get("name", "")).strip()

            entries = list()
            for fld in data.get("folder", list()):
                for s in fld.get("songs", list()):
                    lvl_str = str(s.get("level") or fld.get("name", "")).strip()
                    entries.append((s, lvl_str))
            for e in data.get("data", list()):
                lvl_str = str(e.get("level", "")).strip()
                entries.append((e, lvl_str))

            for e, lvl in entries:
                sha = str(e.get("sha256", "")).lower().strip()
                if sha == "":
                    md5_val = str(e.get("md5", "")).lower().strip()
                    sha = md5_map.get(md5_val, "")
                num = get_diff(sym, lvl, name)
                if sha != "" and lvl != "" and num is not None:
                    if sym != "" and lvl.lower().startswith(sym.lower()):
                        tag = lvl
                    else:
                        tag = sym + lvl

                    if isinstance(num, tuple) and num[0] == "est":
                        _, lo_v, hi_v, f_kind = num
                        if sha not in insane_q_tags or lo_v > insane_q_tags[sha][1]:
                            insane_q_tags[sha] = (tag, lo_v, hi_v, f_kind)
                    else:
                        if sha not in raw_lv:
                            raw_lv[sha] = list()
                        raw_lv[sha].append((num, tag))
        except Exception:
            continue

    # average the top close levels if a song is in multiple tables
    levels = dict()
    for sha, items in raw_lv.items():
        tag_map = dict()
        for num, tag in items:
            tag_map[tag] = num
        uniq = list(tag_map.items())
        uniq.sort(key=lambda x: x[1], reverse=True)

        top_entry = uniq[0]
        top_num = top_entry[1]
        close_nums = list()
        for tag, num in uniq:
            if top_num - num <= 2.0:
                close_nums.append(num)
        avg_num = sum(close_nums) / len(close_nums)

        top_tags = list()
        for tag, num in uniq[:2]:
            top_tags.append(tag)
        levels[sha] = (avg_num, " / ".join(top_tags))

    return meta, levels, insane_q_tags

def score_chart(sha, clr, epg, lpg, egr, lgr, sn, misses, meta, levels, insane_q_tags, chart_cache=None, egd=0, lgd=0):
    # figure out the final burger score for one play
    default_meta = (sha[:12], 0, 0, 0, 0.0, None, None)
    title, mn, raw_lsec, in_lvl, pk, cpath, ban = meta.get(sha, default_meta)

    if sn and sn > 0:
        notes = sn
    else:
        notes = mn
    if notes <= 0:
        return None

    # reuse cached chart info if available
    if chart_cache is not None:
        if sha not in chart_cache:
            chart_cache[sha] = get_chart_info(cpath, raw_lsec, ban)
        info = chart_cache[sha]
    else:
        info = get_chart_info(cpath, raw_lsec, ban)

    lsec, b_uri, p95_tps, jack_rate, gimmick_bonus = info[:5]
    ln_bonus = info[5] if len(info) > 5 else 0.0
    wide_bonus = info[6] if len(info) > 6 else 0.0
    expected_miss = info[7] if len(info) > 7 else 0

    hdr_tag = str(in_lvl) if in_lvl else ""
    stated = f"lv{hdr_tag}" if hdr_tag != "" else "--"

    # pick table level if we have one, otherwise estimate it
    if sha in levels:
        tbl_diff, raw_lbl = levels[sha]
        pat_d = calc_pattern_diff(notes, lsec, pk, p95_tps, jack_rate, gimmick_bonus, ln_bonus, wide_bonus)
        diff = (tbl_diff * 0.90) + (pat_d * 0.10)
        if diff < 1.0:
            diff = 1.0
        if diff > 58.0:
            diff = 58.0
        extra_hdr = (" | " + hdr_tag) if hdr_tag != "" else ""
        lbl = f"{raw_lbl} -> {diff:.1f}{extra_hdr}"
        term_diff = f"{raw_lbl} -> {diff:.1f}"
        is_est = False
    elif sha in insane_q_tags:
        q_info = insane_q_tags[sha]
        if isinstance(q_info, tuple) and len(q_info) == 4:
            q_lbl, lo_v, hi_v, f_kind = q_info
        elif isinstance(q_info, tuple):
            q_lbl, lo_v, hi_v = q_info
            f_kind = "mystery"
        else:
            q_lbl, lo_v, hi_v, f_kind = q_info, 48.5, 66.0, "mystery"

        eff_ln = ln_bonus * 1.35 if f_kind == "ln" else ln_bonus
        eff_gim = gimmick_bonus * 1.25 if f_kind == "soflan" else gimmick_bonus

        if hi_v <= 45.5:
            diff = est_diff(in_lvl, notes, lsec, pk, p95_tps, jack_rate, eff_gim, eff_ln, wide_bonus)
        else:
            diff = calc_pattern_diff(notes, lsec, pk, p95_tps, jack_rate, eff_gim, eff_ln, wide_bonus)

        if diff < lo_v:
            diff = lo_v
        if diff > hi_v:
            diff = hi_v
        extra_hdr = (" | " + hdr_tag) if hdr_tag != "" else ""
        lbl = f"{q_lbl} ({diff:.1f}{extra_hdr})"
        term_diff = f"{q_lbl} ({diff:.1f})"
        is_est = True
    else:
        diff = est_diff(in_lvl, notes, lsec, pk, p95_tps, jack_rate, gimmick_bonus, ln_bonus, wide_bonus)
        if hdr_tag != "":
            lbl = f"~lv{diff:.1f} ...stated {hdr_tag}"
        else:
            lbl = f"~lv{diff:.1f}"
        term_diff = f"~lv{diff:.1f}"
        is_est = True

    # count unplayed notes as misses if the player quit or failed early
    m_cnt = misses or 0
    played_judgments = (epg or 0) + (lpg or 0) + (egr or 0) + (lgr or 0) + (egd or 0) + (lgd or 0) + m_cnt
    unplayed_notes = max(0, notes - played_judgments)
    total_misses = m_cnt + unplayed_notes

    # check if misses fit inside the forgiven 9-chord and impossible 8-chord limit
    is_vfc = (clr >= 1 and total_misses <= expected_miss)
    eff_misses = max(0, total_misses - expected_miss)

    raw_ex = (epg + lpg) * 2 + egr + lgr
    if is_vfc and expected_miss > 0:
        # hitting more notes than the v-fc cap pushes acc above 100% for extra burgers
        adj_notes = max(1, notes - expected_miss)
        acc = raw_ex / (adj_notes * 2)
    else:
        acc = raw_ex / (notes * 2)

    c_mult = get_clear_mult(clr, acc, is_vfc) / 1.25

    plv = diff * ((acc / 0.90) ** 0.35) * (c_mult ** 0.25)
    val = (
        400.0
        * (curve(diff) / NORM_45)
        * ((acc / 0.90) ** 3.2)
        * c_mult
        * len_mult(lsec)
        * miss_mult(eff_misses, notes)
    )

    if lsec > 0:
        mins = int(lsec // 60)
        secs = int(lsec % 60)
        lstr = f"{mins}:{secs:02d}"
    else:
        lstr = "--:--"

    return (val, lbl, clr, acc * 100, lstr, title, plv, b_uri, diff, lsec, is_est, total_misses, term_diff, stated, sha, is_vfc)

def evaluate_scores(score_db, meta, levels, insane_q_tags, chart_cache=None):
    # read score.db and calculate your total weighted burger score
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

    # add together all available bad and poor columns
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

    # grab good counts so early quits count unplayed notes as misses
    has_good_cols = ("egd" in scols) and ("lgd" in scols)
    good_expr = "COALESCE(egd,0)+COALESCE(lgd,0)" if has_good_cols else "0"

    sql_query = f"SELECT sha256,clear,epg,lpg,egr,lgr,{good_expr},notes,{miss_bad_expr},{date_col} FROM score WHERE clear>=1"
    cur.execute(sql_query)
    score_rows = cur.fetchall()

    # score every played song and track your latest play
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

    # sort plays from highest burger score to lowest
    plays.sort(key=lambda item: item[0], reverse=True)
    top_plays = plays[:TOP_N]

    # apply 0.95 rank decay across your top 200 plays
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
