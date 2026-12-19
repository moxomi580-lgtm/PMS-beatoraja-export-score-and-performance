import os
import json
import gzip
import glob
import sqlite3
import urllib.parse
import traceback
import burger_math as bm

#constant
# shared settings pulled from burger_math.py
DIR = bm.DIR
LAMPS = bm.LAMPS
THEME = bm.THEME


# folder and database names
PLAYER_FOLDER_NAME = "player"
SCORE_DB_NAME = "score.db"
SONG_DB_NAME = "songdata.db"
TABLE_FOLDER_NAME = "table"
DEFAULT_TABLE_FILE = "default.json"
OUTPUT_FOLDER_NAME = "outputBurger"
FILE_URI_PREFIX = "file:///"
FILE_URI_PREFIX_LEN = 8
DEFAULT_SAFE_PLAYER = "player"

# output file naming
EXCEL_FILE_PREFIX = "pms_scores_"
EXCEL_FILE_EXT = ".xlsx"
CSV_FILE_EXT = ".csv"
SHEET_TITLE = "PMS Scores"

# difficulty table prefixes and sorting numbers
INSANE_PREFIXES = ("●", "発狂", "P●", "p●")
NORMAL_PREFIXES = ("lv", "Lv", "LV", "Ｌｖ", "○", "PLv", "Plv")
OTHER_BMS_PREFIXES = ("★★", "★", "st", "sl", "▽")
INSANE_KEYWORD = "insane"
INSANE_KANJI = "発狂"
PMS_KEYWORD = "pms"

UNRATED_UNKNOWN_SORT = 999.4
UNRATED_UNKNOWN_LABEL = "999?"
UNRATED_LN_SORT = 999.3
UNRATED_LN_LABEL = "999LN"
UNRATED_SOFLAN_SORT = 999.2
UNRATED_SOFLAN_LABEL = "999soflan"
UNRATED_DEFAULT_SORT = 999.1
UNRATED_DEFAULT_LABEL = "999unrated"

INSANE_BASE_SORT = 100.0
NORMAL_MAX_CAP = 45.5
PLUS_LEVEL_OFFSET = 0.5
NO_TABLE_FALLBACK_SORT = 1.0

# pop'n 100,000-point score weights
PMS_MAX_SCORE = 100000.0
PMS_GREAT_WEIGHT = 0.7
PMS_GOOD_WEIGHT = 0.4
SECONDS_PER_MINUTE = 60.0

# excel colors, fonts, and cell dimensions
TITLE_FONT_SIZE = 14
PRIMARY_TEXT_HEX = THEME["text_primary"].lstrip("#")
PANEL_BG_HEX = THEME["bg_panel"].lstrip("#")
HEADER_BG_HEX = THEME["bg_panel_alt"].lstrip("#")
TITLE_ROW_HEIGHT = 28
HEADER_ROW_HEIGHT = 24
DATA_ROW_HEIGHT = 33
BANNER_IMG_WIDTH = 150
BANNER_IMG_HEIGHT = 40

COL_WIDTHS = {
    "A": 46,
    "B": 23,
    "C": 18,
    "D": 14,
    "E": 14,
    "F": 12,
    "G": 13,
    "H": 13,
    "I": 12
}

# check if pillow is installed so we can embed banner pictures into excel
try:
    from PIL import Image
    HAS_PIL = True
except Exception:
    HAS_PIL = False

# file path, diff table

def uri_to_local_path(uri):
    # turn a file:/// web link back into a normal windows file path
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

def parse_table_level(sym, lvl, name=""):
    # normal lv1, lv 45.5: 1 - 45.5
    # insane P0, P20: 100 - 120+
    # ?, ln, soflan, pending: 999?, 999ln, 999soflan, 999unrated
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

    is_other_bms = comb.startswith(OTHER_BMS_PREFIXES)

    # level text
    nums = ""
    for ch in lvl:
        is_digit = ch.isdigit()
        is_dot = (ch == ".")
        if is_digit or is_dot:
            nums = nums + ch

    # handle special folders 999
    if nums == "":
        clean_lvl = lvl.strip()
        if clean_lvl == "":
            return None

        if is_insane or is_normal or is_other_bms:
            if "?" in clean_lvl:
                return UNRATED_UNKNOWN_SORT, UNRATED_UNKNOWN_LABEL
            if "◆" in clean_lvl:
                return UNRATED_LN_SORT, UNRATED_LN_LABEL
            if "~" in clean_lvl or "～" in clean_lvl:
                return UNRATED_SOFLAN_SORT, UNRATED_SOFLAN_LABEL
            return UNRATED_DEFAULT_SORT, UNRATED_DEFAULT_LABEL

        return None

    val = float(nums)
    has_plus = "+" in lvl
    plus_add = PLUS_LEVEL_OFFSET if has_plus else 0.0

    # insane tables start at 100
    if is_insane:
        num_lv = INSANE_BASE_SORT + val + plus_add
        disp = int(num_lv) if num_lv.is_integer() else round(num_lv, 2)
        return num_lv, disp

    # normal 1 to 45.5
    if is_normal:
        raw_norm = val + plus_add
        num_lv = min(raw_norm, NORMAL_MAX_CAP)
        disp = int(num_lv) if num_lv.is_integer() else round(num_lv, 2)
        return num_lv, disp

    return None

def load_table_map(md5_map):
    # scan every difficulty table file inside the table/ folder
    levels = dict()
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

            # gather all song entries from folder groups or flat data lists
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

            # match each song's sha256 (or md5) to its parsed table level
            for entry_obj, lvl_str in entries:
                sha = str(entry_obj.get("sha256", "")).lower().strip()
                if sha == "":
                    md5_val = str(entry_obj.get("md5", "")).lower().strip()
                    sha = md5_map.get(md5_val, "")

                if sha != "" and lvl_str != "":
                    parsed = parse_table_level(sym, lvl_str, name)
                    if parsed is not None:
                        is_new = sha not in levels
                        if is_new or parsed[0] > levels[sha][0]:
                            levels[sha] = parsed
        except Exception:
            continue

    return levels

def calc_total_score(db_score, cool, great, good, notes):
    # use saved score if present or calculate 100k score
    if db_score and db_score > 0:
        return int(db_score)
    if not notes or notes <= 0:
        return 0

    weighted_hits = cool + (PMS_GREAT_WEIGHT * great) + (PMS_GOOD_WEIGHT * good)
    raw_score = PMS_MAX_SCORE * (weighted_hits / notes)
    rounded_score = int(round(raw_score))
    return rounded_score

# db read, build rows

def get_chart_rows(score_db):
    # step 1: read song titles, lengths, and banner paths from songdata.db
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
        path_expr = "path" if "path" in available_cols else "NULL"
        ban_expr = "banner" if "banner" in available_cols else "NULL"

        sql_query = (
            f"SELECT sha256,{md5_expr},title,subtitle,notes,"
            f"{len_expr},{lvl_expr},{path_expr},{ban_expr} FROM song"
        )
        cur.execute(sql_query)
        song_rows = cur.fetchall()

        for sha, md5, title, subtitle, notes, length, lvl, path, banner in song_rows:
            if sha:
                clean_sha = sha.lower()
                if subtitle:
                    full_title = f"{title} {subtitle}".strip()
                else:
                    full_title = title or clean_sha[:12]

                if length and length > 1000:
                    full_len_sec = length / 1000.0
                else:
                    full_len_sec = length or 0

                safe_notes = notes or 0
                safe_lvl = lvl or 0

                meta[clean_sha] = (full_title, safe_notes, full_len_sec, safe_lvl, path, banner)
                if md5:
                    md5_map[md5.lower()] = clean_sha

        conn.close()

    levels = load_table_map(md5_map)

    # step 2: read best score, best clear lamp, lowest miss+bad, and play count from score.db
    best = dict()
    db_uri = f"file:{score_db}?mode=ro"
    conn = sqlite3.connect(db_uri, uri=True)
    cur = conn.cursor()
    cur.execute("PRAGMA table_info(score)")
    score_col_rows = cur.fetchall()

    scols = set()
    for row in score_col_rows:
        col_name = row[1].lower()
        scols.add(col_name)

    # add early/late bads and misses
    mb_cols = list()
    for col_name in ("ebd", "lbd", "epr", "lpr"):
        if col_name in scols:
            mb_cols.append(col_name)

    if len(mb_cols) > 0:
        coalesce_parts = list()
        for col_name in mb_cols:
            coalesce_parts.append(f"COALESCE({col_name},0)")
        mb_expr = "+".join(coalesce_parts)
    else:
        mb_expr = "0"

    has_good_cols = ("egd" in scols) and ("lgd" in scols)
    good_expr = "COALESCE(egd,0)+COALESCE(lgd,0)" if has_good_cols else "0"
    score_expr = "COALESCE(score,0)" if "score" in scols else "0"
    pc_expr = "COALESCE(playcount,1)" if "playcount" in scols else "1"

    sql_query = f"SELECT sha256,clear,epg,lpg,egr,lgr,{good_expr},notes,{mb_expr},{score_expr},{pc_expr} FROM score WHERE clear>=1"
    cur.execute(sql_query)
    score_rows = cur.fetchall()

    for sha, clr, epg, lpg, egr, lgr, good, sn, misses, db_sc, pcount in score_rows:
        clean_sha = sha.lower()
        default_meta = (clean_sha[:12], 0, 0, 0, None, None)
        song_info = meta.get(clean_sha, default_meta)
        meta_notes = song_info[1]

        if sn and sn > 0:
            notes = sn
        else:
            notes = meta_notes

        cool_hits = (epg or 0) + (lpg or 0)
        great_hits = (egr or 0) + (lgr or 0)
        good_hits = good or 0
        ex_score = (cool_hits * 2) + great_hits
        tot_score = calc_total_score(db_sc, cool_hits, great_hits, good_hits, notes)
        m_cnt = misses or 0
        plays_cnt = pcount or 1

        if clean_sha not in best:
            best[clean_sha] = [tot_score, ex_score, clr, sn or 0, m_cnt, plays_cnt]
        else:
            entry = best[clean_sha]
            is_higher_score = tot_score > entry[0]
            is_tied_higher_ex = (tot_score == entry[0]) and (ex_score > entry[1])

            if is_higher_score or is_tied_higher_ex:
                entry[0] = tot_score
                entry[1] = ex_score
                if sn and sn > 0:
                    entry[3] = sn

            if clr > entry[2]:
                entry[2] = clr
            if m_cnt < entry[4]:
                entry[4] = m_cnt
            entry[5] = entry[5] + plays_cnt

    conn.close()

    # step 3: combine song info and best stats into excel rows
    rows = list()
    for sha, stats in best.items():
        tot_score = stats[0]
        ex_score = stats[1]
        clr = stats[2]
        sn = stats[3]
        misses = stats[4]
        plays_cnt = stats[5]

        default_meta = (sha[:12], 0, 0, 0, None, None)
        title, meta_notes, full_len_sec, in_lvl, cpath, ban = meta.get(sha, default_meta)

        if sn > 0:
            notes = sn
        else:
            notes = meta_notes

        if notes <= 0:
            continue

        max_ex = notes * 2
        acc = (ex_score / max_ex) * 100.0
        lamp = LAMPS.get(clr, "--")
        miss_disp = f"{misses} / {int(notes)}"

        # group 0 = song is in a table (first)
        # group 1 = song is not in any table (second)
        if sha in levels:
            num_lv, diff_display = levels[sha]
            group_order = 0
            level_sort = -num_lv
        elif in_lvl and in_lvl > 0:
            group_order = 1
            level_sort = -float(in_lvl)
            diff_display = f"{in_lvl} (no table)"
        else:
            group_order = 1
            level_sort = NO_TABLE_FALLBACK_SORT
            diff_display = "-- (no table)"

        # song length minutes:seconds
        if full_len_sec and full_len_sec > 0:
            mins = int(full_len_sec // SECONDS_PER_MINUTE)
            secs = int(full_len_sec % SECONDS_PER_MINUTE)
            len_str = f"{mins}:{secs:02d}"
        else:
            len_str = "--:--"

        # banner
        banner_path = ""
        if cpath:
            is_abs = os.path.isabs(cpath)
            full_chart_path = cpath if is_abs else os.path.join(DIR, cpath)
            if os.path.exists(full_chart_path):
                chart_dir = os.path.dirname(full_chart_path)
                b_uri = bm.resolve_img(chart_dir, ban)
                banner_path = uri_to_local_path(b_uri)

        row_tuple = (
            group_order,
            level_sort,
            -tot_score,
            title.lower(),
            title,
            banner_path,
            diff_display,
            tot_score,
            miss_disp,
            lamp,
            round(acc, 2),
            len_str,
            plays_cnt
        )
        rows.append(row_tuple)

    # sort table chart first, then no-table chart, sorted by best score
    rows.sort(key=lambda r: (r[0], r[1], r[2], r[3]))
    return rows

# excel csv export

def export_excel(player_name, rows):
    # remove special characters from name
    safe_player = ""
    for ch in player_name:
        if ch.isalnum() or ch in (" ", "-", "_"):
            safe_player = safe_player + ch

    clean_player = safe_player.strip()
    if clean_player == "":
        clean_player = DEFAULT_SAFE_PLAYER

    # outputBurger folder
    out_dir = os.path.join(DIR, OUTPUT_FOLDER_NAME)
    os.makedirs(out_dir, exist_ok=True)

    # save file
    try:
        import openpyxl
        from openpyxl.styles import Font, Alignment, PatternFill
        if HAS_PIL:
            from openpyxl.drawing.image import Image as XLImage
    except ImportError:
        import csv
        csv_filename = f"{EXCEL_FILE_PREFIX}{clean_player}{CSV_FILE_EXT}"
        out_csv = os.path.join(out_dir, csv_filename)

        csv_file = open(out_csv, "w", newline="", encoding="utf-8-sig")
        writer = csv.writer(csv_file)
        writer.writerow(["Player", player_name])
        writer.writerow(["Title", "Banner Path", "Table Difficulty", "TOTAL Score", "Miss + BAD", "Clear Lamp", "EX Accuracy", "Chart Length", "Play Count"])

        for row_item in rows:
            title = row_item[4]
            bpath = row_item[5]
            diff_disp = row_item[6]
            tot_score = row_item[7]
            miss_disp = row_item[8]
            lamp = row_item[9]
            acc = row_item[10]
            len_str = row_item[11]
            plays_cnt = row_item[12]

            acc_str = f"{acc:.2f}%"
            writer.writerow([title, bpath, diff_disp, tot_score, miss_disp, lamp, acc_str, len_str, plays_cnt])

        csv_file.close()
        print(f"openpyxl not installed exported CSV instead:\n{out_csv}")
        return

    # new excel workbook
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = SHEET_TITLE

    # row 1: plyaer name
    ws.append([f"Player: {player_name}"])
    ws.merge_cells("A1:I1")
    ws["A1"].font = Font(bold=True, size=TITLE_FONT_SIZE, color=PRIMARY_TEXT_HEX)
    ws["A1"].fill = PatternFill(start_color=PANEL_BG_HEX, end_color=PANEL_BG_HEX, fill_type="solid")
    ws["A1"].alignment = Alignment(horizontal="left", vertical="center")
    ws.row_dimensions[1].height = TITLE_ROW_HEIGHT

    # row 2: column headers
    headers = [
        "Title", "Banner", "Table Difficulty", "TOTAL Score",
        "Miss + BAD", "Clear Lamp", "EX Accuracy", "Chart Length", "Play Count"
    ]
    ws.append(headers)
    header_fill = PatternFill(start_color=HEADER_BG_HEX, end_color=HEADER_BG_HEX, fill_type="solid")
    header_font = Font(bold=True, color=PRIMARY_TEXT_HEX)


    for cell in ws[2]:
        cell.font = header_font
        cell.fill = header_fill
        cell.alignment = Alignment(horizontal="center", vertical="center")
    ws.row_dimensions[2].height = HEADER_ROW_HEIGHT

    # col width
    for col_letter, col_width in COL_WIDTHS.items():
        ws.column_dimensions[col_letter].width = col_width

    # write songs to spreadsheet
    num_rows = len(rows)
    for idx in range(num_rows):
        excel_row_num = idx + 3
        row_item = rows[idx]

        title = row_item[4]
        bpath = row_item[5]
        diff_disp = row_item[6]
        tot_score = row_item[7]
        miss_disp = row_item[8]
        lamp = row_item[9]
        acc = row_item[10]
        len_str = row_item[11]
        plays_cnt = row_item[12]

        acc_decimal = acc / 100.0
        ws.append([title, "", diff_disp, tot_score, miss_disp, lamp, acc_decimal, len_str, plays_cnt])
        ws.row_dimensions[excel_row_num].height = DATA_ROW_HEIGHT

        ws.cell(excel_row_num, 4).number_format = "#,##0"
        ws.cell(excel_row_num, 7).number_format = "0.00%"

        # left-align the song title and center everything else
        ws.cell(excel_row_num, 1).alignment = Alignment(vertical="center", horizontal="left")
        for col_i in range(2, 10):
            ws.cell(excel_row_num, col_i).alignment = Alignment(vertical="center", horizontal="center")

        # embed the banner picture
        if bpath != "" and HAS_PIL:
            try:
                b_img = XLImage(bpath)
                b_img.width = BANNER_IMG_WIDTH
                b_img.height = BANNER_IMG_HEIGHT
                cell_anchor = f"B{excel_row_num}"
                ws.add_image(b_img, cell_anchor)
            except Exception:
                pass

    # save excel to outputBurger
    xlsx_filename = f"{EXCEL_FILE_PREFIX}{clean_player}{EXCEL_FILE_EXT}"
    out_xlsx = os.path.join(out_dir, xlsx_filename)
    wb.save(out_xlsx)

    print(f"Exported {num_rows} scores for '{player_name}' to:\n{out_xlsx}")
    if not HAS_PIL:
        print("(Note: install Pillow via 'pip install pillow' if you want banner pictures embedded)")

if __name__ == "__main__":
    try:
        player_dir, player_name = bm.get_player()
        score_db = os.path.join(DIR, PLAYER_FOLDER_NAME, player_dir, SCORE_DB_NAME)

        if not os.path.exists(score_db):
            print(f"Missing {score_db}")
        else:
            rows = get_chart_rows(score_db)
            export_excel(player_name, rows)
    except Exception:
        traceback.print_exc()
    finally:
        input("\nPress Enter to close...")
