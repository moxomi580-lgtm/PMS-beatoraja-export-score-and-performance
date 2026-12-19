import os
import sqlite3
import unicodedata
import html
import webbrowser
import traceback
import burger_math as bm
import urllib.parse
import wave

# constant
DIR = bm.DIR
DECAY = bm.DECAY
TOP_N = bm.TOP_N
SHOW_N = bm.SHOW_N
UNIT = bm.UNIT
FC_TAG = bm.FC_TAG
LAMPS = bm.LAMPS
THEME = bm.THEME

AUDIO_EXTS = (".ogg", ".wav", ".mp3", ".flac")

# folder and database names
PLAYER_FOLDER_NAME = "player"
SCORE_DB_NAME = "score.db"
OUTPUT_FOLDER_NAME = "outputBurger"
HTML_FILE_PREFIX = "pms_rating_"
HTML_FILE_EXT = ".html"
DEFAULT_SAFE_PLAYER = "player"

# pop'n 100k score weights
PMS_MAX_SCORE = 100000.0
PMS_GREAT_WEIGHT = 0.7
PMS_GOOD_WEIGHT = 0.4

# terminal text width and column sizes
WIDE_CHAR_CODES = ("W", "F")
WIDE_CHAR_WIDTH = 2
NARROW_CHAR_WIDTH = 1
TERM_LINE_WIDTH = 102
TERM_DIFF_COL_WIDTH = 13
TERM_TITLE_COL_WIDTH = 26

# html table empty-row defaults
EMPTY_TITLE_SORT = "zzzzzz"
EMPTY_MISS_SORT = 999999
DEFAULT_HI_SCORE = 1.0
DEFAULT_LO_SCORE = 0.0

# preview audio

def get_audio_seconds(fp):
    # fast audio length in seconds (reads headers + tail only)
    ext = os.path.splitext(fp)[1].lower()
    if ext == ".wav":
        try:
            w = wave.open(fp, "rb")
            frames = w.getnframes()
            rate = w.getframerate()
            w.close()
            if rate > 0:
                return frames / float(rate)
        except Exception:
            pass
    elif ext == ".ogg":
        try:
            sz = os.path.getsize(fp)
            f = open(fp, "rb")
            head = f.read(256)
            if sz > 65536:
                f.seek(sz - 65536)
            tail = f.read()
            f.close()

            idx = head.find(b"vorbis")
            rate = 44100
            if idx != -1 and len(head) >= idx + 15:
                r = int.from_bytes(head[idx + 11:idx + 15], "little")
                if r > 0:
                    rate = r

            pos = tail.rfind(b"OggS")
            if pos != -1 and len(tail) >= pos + 14:
                granule = int.from_bytes(tail[pos + 6:pos + 14], "little")
                if granule > 0 and rate > 0:
                    return granule / float(rate)
        except Exception:
            pass

    # fallback for damaged headers
    try:
        return os.path.getsize(fp) / 16000.0
    except Exception:
        return 0.0

def get_preview_audio(cpath):
    # #PREVIEW first, then longest bgm channel 01, then longest #WAV fallback
    # I DO NOT WANT TO MAKE NEW AUDIO FILE FROM KEYSOUNDS
    if not cpath:
        return ""

    is_abs = os.path.isabs(cpath)
    fp = cpath if is_abs else os.path.join(DIR, cpath)
    if not os.path.exists(fp):
        return ""

    cdir = os.path.dirname(fp)
    preview_rel = ""
    wav_map = dict()
    bgm_codes = list()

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

        for raw_ln in text.splitlines():
            ln = raw_ln.strip()
            if not ln.startswith("#"):
                continue

            up = ln.upper()
            if up.startswith("#PREVIEW "):
                parts = ln.split(None, 1)
                if len(parts) > 1:
                    preview_rel = parts[1].strip().strip('"')
                    break
            elif up.startswith("#WAV") and len(ln) > 7 and ln[6] == " ":
                code = up[4:6]
                parts = ln.split(None, 1)
                if len(parts) > 1:
                    wav_map[code] = parts[1].strip().strip('"')
            elif len(ln) > 7 and ln[1:4].isdigit() and ln[4:6] == "01" and ln[6] == ":":
                data = up[7:].strip()
                for i in range(0, len(data) - 1, 2):
                    obj = data[i:i + 2]
                    if obj != "00" and obj not in bgm_codes:
                        bgm_codes.append(obj)
    except Exception:
        return ""

    def resolve_audio(rel_name):
        cand = os.path.join(cdir, rel_name)
        if os.path.exists(cand):
            return cand
        base_path, _ = os.path.splitext(cand)
        for ext in AUDIO_EXTS:
            alt_cand = base_path + ext
            if os.path.exists(alt_cand):
                return alt_cand
        return ""

    # 1. check #PREVIEW first
    if preview_rel != "":
        found_path = resolve_audio(preview_rel)
        if found_path != "":
            full = os.path.abspath(found_path).replace("\\", "/")
            return "file:///" + urllib.parse.quote(full)

    # 2. check channel 01 BGM files first (pick longest)
    bgm_rels = list()
    for code in bgm_codes:
        if code in wav_map:
            rel = wav_map[code]
            if rel not in bgm_rels:
                bgm_rels.append(rel)

    best_path = ""
    best_len = -1.0

    for rel_name in bgm_rels:
        found_path = resolve_audio(rel_name)
        if found_path != "":
            sec = get_audio_seconds(found_path)
            if sec > best_len:
                best_len = sec
                best_path = found_path

    # 3. only check remaining #WAVs if channel 01 had no audio files
    if best_path == "":
        for rel_name in wav_map.values():
            if rel_name in bgm_rels:
                continue
            found_path = resolve_audio(rel_name)
            if found_path != "":
                sec = get_audio_seconds(found_path)
                if sec > best_len:
                    best_len = sec
                    best_path = found_path

    if best_path != "":
        full = os.path.abspath(best_path).replace("\\", "/")
        start_tag = "#t=35" if best_len > 40 else ""
        return "file:///" + urllib.parse.quote(full) + start_tag

    return ""

# terminal

def pad_vis(txt, width):
    out_chars = list()
    cur_width = 0
    text_str = str(txt)

    for ch in text_str:
        ea_type = unicodedata.east_asian_width(ch)
        if ea_type in WIDE_CHAR_CODES:
            char_width = WIDE_CHAR_WIDTH
        else:
            char_width = NARROW_CHAR_WIDTH

        if (cur_width + char_width) > width:
            break

        out_chars.append(ch)
        cur_width = cur_width + char_width

    missing_spaces = width - cur_width
    pad_str = " " * missing_spaces
    joined_text = "".join(out_chars)
    padded_result = joined_text + pad_str
    return padded_result

# score, note count read

def load_chart_stats(score_db, meta):
    # read the highest score, note count
    best_scores = dict()
    note_counts = dict()

    db_uri = f"file:{score_db}?mode=ro"
    conn = sqlite3.connect(db_uri, uri=True)
    cur = conn.cursor()
    cur.execute("PRAGMA table_info(score)")
    col_rows = cur.fetchall()

    scols = set()
    for row in col_rows:
        col_name = row[1].lower()
        scols.add(col_name)

    has_good_cols = ("egd" in scols) and ("lgd" in scols)
    good_expr = "COALESCE(egd,0)+COALESCE(lgd,0)" if has_good_cols else "0"
    score_expr = "COALESCE(score,0)" if "score" in scols else "0"

    sql_query = f"SELECT sha256,epg,lpg,egr,lgr,{good_expr},notes,{score_expr} FROM score WHERE clear>=1"
    cur.execute(sql_query)
    score_rows = cur.fetchall()

    for sha, epg, lpg, egr, lgr, good, sn, db_sc in score_rows:
        clean_sha = sha.lower()
        default_meta = (clean_sha[:12], 0, 0, 0, 0.0, None, None)
        song_info = meta.get(clean_sha, default_meta)
        meta_notes = song_info[1]

        if sn and sn > 0:
            notes = sn
        else:
            notes = meta_notes

        if notes and notes > 0:
            note_counts[clean_sha] = int(notes)

        # use saved score if present, otherwise calculate from cool/great/good counts
        if db_sc and db_sc > 0:
            tot = int(db_sc)
        elif notes and notes > 0:
            cool_hits = (epg or 0) + (lpg or 0)
            great_hits = (egr or 0) + (lgr or 0)
            good_hits = good or 0

            weighted_hits = cool_hits + (PMS_GREAT_WEIGHT * great_hits) + (PMS_GOOD_WEIGHT * good_hits)
            raw_tot = PMS_MAX_SCORE * (weighted_hits / notes)
            tot = int(round(raw_tot))
        else:
            tot = 0

        is_new_song = clean_sha not in best_scores
        if is_new_song or tot > best_scores[clean_sha]:
            best_scores[clean_sha] = tot

    conn.close()
    return best_scores, note_counts

# build html

def write_html(player_name, total, skill_str, all_plays, best_scores, note_counts, meta):
    # highest and lowest burger values scale font
    num_plays = len(all_plays)
    if num_plays > 0:
        first_play = all_plays[0]
        last_play = all_plays[-1]
        hi = first_play[0]
        lo = last_play[0]
    else:
        hi = DEFAULT_HI_SCORE
        lo = DEFAULT_LO_SCORE

    # turn THEME["bg_panel"] hex color into rgb
    panel_hex = THEME["bg_panel"].lstrip("#")
    panel_r = int(panel_hex[0:2], 16)
    panel_g = int(panel_hex[2:4], 16)
    panel_b = int(panel_hex[4:6], 16)

    # build one html table row for every played song
    rows = list()
    for rank_idx in range(num_plays):
        play = all_plays[rank_idx]
        rank_num = rank_idx + 1

        val = play[0]
        lbl = play[1]
        clr = play[2]
        acc = play[3]
        lstr = play[4]
        title = play[5]
        plv = play[6]
        b_uri = play[7]
        diff = play[8]
        lsec = play[9]
        is_est = play[10]
        misses = play[11]
        sha = play[14]

        # find preview or fallback audio
        default_meta = (sha[:12], 0, 0, 0, 0.0, None, None)
        song_info = meta.get(sha, default_meta)
        cpath = song_info[5]
        audio_uri = get_preview_audio(cpath)

        if audio_uri != "":
            play_btn = f"<button class='aud-btn' onclick='playAud(this, \"{audio_uri}\")' title='preview audio'>▶</button>"
        else:
            play_btn = ""

        tot_sc = best_scores.get(sha, 0)
        tot_notes = note_counts.get(sha, 0)
        if tot_notes > 0:
            miss_txt = f"{misses} / {tot_notes}"
        else:
            miss_txt = f"{misses} / --"

        # scores past rank 200 get 0 weight and stay hidden, can expand
        if rank_idx < TOP_N:
            rank_weight = DECAY ** rank_idx
            wtd = val * rank_weight
            row_cls = ""
        else:
            wtd = 0.0
            row_cls = " class='extra'"

        est_cls = " class='est'" if is_est else ""
        song_est = " est" if is_est else ""

        if b_uri != "":
            img_tag = f'<img src="{b_uri}" alt="">'
            has_ban = "1"
            fade_left = f"rgba({panel_r},{panel_g},{panel_b},0.88)"
            fade_right = f"rgba({panel_r},{panel_g},{panel_b},0.58)"
            title_bg = f" style='background-image: linear-gradient(90deg, {fade_left} 0%, {fade_right} 100%), url(\"{b_uri}\");'"
        else:
            img_tag = '<div class="noban"></div>'
            has_ban = "0"
            title_bg = ""


        wtd_px = bm.burger_px(wtd, hi, lo)
        val_px = bm.burger_px(val, hi, lo)
        lamp_txt = LAMPS.get(clr, "--")
        raw_perf_txt = bm.format_skill_lv(plv)
        perf_txt = html.escape(raw_perf_txt)

        # clean labels
        if is_est:
            if " ...stated " in lbl:
                lbl = lbl.replace(" ...stated ", " || ")
            else:
                lbl = lbl.replace(" (", " (~")
                lbl = lbl.replace(" | ", " || ")
        else:
            lbl = lbl.replace(" (", " (~")
            lbl = lbl.replace(" -> ", " -> ~")
            lbl = lbl.replace(" | ", " || ")
            if " / " in lbl and " -> " in lbl:
                split_parts = lbl.split(" -> ", 1)
                left_tags = split_parts[0]
                right_side = split_parts[1]
                first_tag = left_tags.split(" / ")[0]
                lbl = f"{first_tag} -> {right_side}"

        lbl_txt = html.escape(lbl)
        title_txt = html.escape(title)
        title_low = html.escape(title.lower())

        row_html = (
            f"<tr{row_cls}>"
            f"<td data-v='{rank_num}'>{rank_num}</td>"
            f"<td class='title{song_est}' data-s='{title_low}'{title_bg}><div class='title-wrap'>{play_btn}<span>{title_txt}</span></div></td>"
            f"<td data-v='{val:.4f}' style='font-size:{val_px:.1f}px'><b>{val:.2f}</b>{UNIT}</td>"
            f"<td data-v='{wtd:.4f}' style='font-size:{wtd_px:.1f}px'>{wtd:.2f}{UNIT}</td>"
            f"<td data-v='{diff:.4f}'{est_cls}><b>{lbl_txt}</b></td>"
            f"<td data-v='{tot_sc}'>{tot_sc:,}</td>"
            f"<td data-v='{misses}'>{miss_txt}</td>"
            f"<td data-v='{acc:.4f}'>{acc:.2f}%</td>"
            f"<td data-v='{plv:.4f}'{est_cls}><b>{perf_txt}</b></td>"
            f"<td data-v='{clr}'>{lamp_txt}</td>"
            f"<td data-v='{lsec:.2f}'>{lstr}</td>"
            f"<td class='ban' data-v='{has_ban}'>{img_tag}</td>"
            f"</tr>"
        )
        rows.append(row_html)

    # < 200 plays fill empty rows
    for empty_idx in range(num_plays, TOP_N):
        empty_rank = empty_idx + 1
        empty_html = (
            f"<tr class='empty'>"
            f"<td data-v='{empty_rank}'>{empty_rank}</td>"
            f"<td class='title' data-s='{EMPTY_TITLE_SORT}'>empty &amp; unweighted</td>"
            f"<td data-v='0'>0.00{UNIT}</td>"
            f"<td data-v='0'>0.00{UNIT}</td>"
            f"<td data-v='-1'>--</td>"
            f"<td data-v='-1'>--</td>"
            f"<td data-v='{EMPTY_MISS_SORT}'>-- / --</td>"
            f"<td data-v='-1'>--</td>"
            f"<td data-v='-1'>--</td>"
            f"<td data-v='-1'>--</td>"
            f"<td data-v='-1'>--:--</td>"
            f"<td class='ban' data-v='-1'><div class='noban'></div></td>"
            f"</tr>"
        )
        rows.append(empty_html)

    extra_count = max(0, num_plays - TOP_N)
    if extra_count > 0:
        btn = f"<div class='mw'><button id='mb' onclick='tog()'>Show Past 200 Scores ({extra_count} more)</button></div>"
    else:
        btn = ""

    # style
    css = f"""
    * {{ font-family: "Segoe UI", "Meiryo", sans-serif; }}
    body {{ background: {THEME["bg_main"]}; color: {THEME["text_secondary"]}; padding: 22px; max-width: 1850px; width: 96%; margin: auto; font-size: 16px; }}
    h2 {{ color: {THEME["text_primary"]}; font-weight: 700; }}
    table {{ width: 100%; border-collapse: collapse; background: {THEME["bg_panel"]}; border: 1px solid {THEME["border_main"]}; font-size: 15px; }}
    th, td {{ padding: 10px 14px; border: 1px solid {THEME["border_subtle"]}; text-align: left; vertical-align: middle; }}
    thead th:nth-child(odd), tbody td:nth-child(odd) {{ background-color: {THEME["bg_panel"]}; }}
    thead th:nth-child(even), tbody td:nth-child(even) {{ background-color: {THEME["bg_panel_alt"]}; }}
    th {{ color: {THEME["text_primary"]}; font-weight: 700; cursor: pointer; user-select: none; white-space: nowrap; }}
    th:hover {{ background-color: {THEME["bg_header_hover"]}; }}
    tbody tr:hover td {{ background-color: {THEME["bg_hover"]} !important; color: {THEME["text_hover"]}; }}
    .est {{ color: {THEME["text_estimated"]}; }}
    tbody tr.empty td {{ color: {THEME["text_muted"]}; font-style: italic; }}
    td.title {{ background-size: cover; background-position: center; background-repeat: no-repeat; min-width: 240px; max-width: 340px; }}
    .title-wrap {{ display: flex; align-items: center; gap: 8px; }}
    .aud-btn {{ background: {THEME["bg_panel_alt"]}; color: {THEME["text_primary"]}; border: 1px solid {THEME["border_main"]}; border-radius: 4px; padding: 2px 7px; font-size: 12px; cursor: pointer; flex-shrink: 0; }}
    .aud-btn:hover {{ background: {THEME["bg_btn_hover"]}; }}
    td.ban {{ width: 165px; text-align: center; padding: 6px 10px; }}
    td.ban img, .noban {{ width: 150px; height: 40px; object-fit: cover; object-position: center; border-radius: 4px; border: 1px solid {THEME["border_main"]}; background: #000000; display: block; margin: auto; }}
    tbody tr.extra {{ display: none; }}
    tbody.all tr.extra {{ display: table-row; }}
    .mw {{ margin-top: 16px; text-align: center; }}
    .rt {{ font-size: 32px; font-weight: 700; color: {THEME["text_primary"]}; }}
    .sk {{ font-size: 20px; font-weight: 700; color: {THEME["text_secondary"]}; margin-left: 14px; }}
    #mb {{ background: {THEME["bg_panel"]}; color: {THEME["text_primary"]}; border: 1px solid {THEME["border_main"]}; padding: 12px 24px; font-size: 16px; font-weight: 700; border-radius: 8px; cursor: pointer; }}
    #mb:hover {{ background: {THEME["bg_btn_hover"]}; }}
    """

    # click any table header sorts that column
    js = f"""
    <script>
    let sc = -1, sd = 1, on = false;
    let curAud = null, curBtn = null;
    function playAud(btn, src) {{
        if (curAud && curBtn === btn) {{
            curAud.pause();
            curAud = null;
            btn.textContent = '▶';
            curBtn = null;
            return;
        }}
        if (curAud) {{
            curAud.pause();
            if (curBtn) curBtn.textContent = '▶';
        }}
        curAud = new Audio(src);
        curAud.volume = 0.65;
        curBtn = btn;
        btn.textContent = '■';
        curAud.onended = () => {{ btn.textContent = '▶'; curAud = null; curBtn = null; }};
        curAud.play();
    }}
    document.querySelectorAll('th').forEach((h, i) => {{
        h.onclick = () => {{
            if (sc === i) {{ sd = -sd; }}
            else {{ sd = (i === 0 || i === 1 || i === 6) ? 1 : -1; }}
            sc = i;
            const b = document.querySelector('tbody');
            const arr = Array.from(b.rows);
            arr.sort((x, y) => {{
                const a = x.cells[i], c = y.cells[i];
                if (a.dataset.v) {{
                    return (parseFloat(a.dataset.v) - parseFloat(c.dataset.v)) * sd;
                }}
                return a.dataset.s.localeCompare(c.dataset.s) * sd;
            }});
            arr.forEach(r => b.appendChild(r));
        }};
    }});
    function tog() {{
        on = !on;
        document.querySelector('tbody').classList.toggle('all', on);
        document.getElementById('mb').textContent = on ? 'hide > 200 scores' : 'show > 200 scores ({extra_count} more)';
    }}
    </script>
    """

    safe_name = html.escape(player_name)
    safe_skill = html.escape(skill_str)
    all_rows_str = "".join(rows)

    page = (
        f"<!DOCTYPE html><meta charset='utf-8'><title>{safe_name} {UNIT}</title><style>{css}</style>"
        f"<div class='top'><h2>{safe_name} ({num_plays} total plays - top {TOP_N} slots weighted)</h2>"
        f"<div><span class='rt'>{total:,.2f}{UNIT}</span><span class='sk'>skill level: {safe_skill}</span></div></div>"
        f"<table><thead><tr>"
        f"<th>rank</th><th>title</th><th>RAW {UNIT}</th><th>weighted {UNIT}</th><th>difficulty</th>"
        f"<th>TOTAL score</th><th>miss + BAD</th><th>EX accuracy</th><th>performance</th><th>clear</th><th>drain time</th><th>banner</th>"
        f"</tr></thead><tbody>{all_rows_str}</tbody></table>{btn}{js}"
    )

    # remove special characters from name
    safe_player = ""
    for ch in player_name:
        if ch.isalnum() or ch in (" ", "-", "_"):
            safe_player = safe_player + ch

    clean_player = safe_player.strip()
    if clean_player == "":
        clean_player = DEFAULT_SAFE_PLAYER

    # save to outputBurger and open it in the web browser
    out_dir = os.path.join(DIR, OUTPUT_FOLDER_NAME)
    os.makedirs(out_dir, exist_ok=True)
    out_filename = f"{HTML_FILE_PREFIX}{clean_player}{HTML_FILE_EXT}"
    out_path = os.path.join(out_dir, out_filename)

    html_file = open(out_path, "w", encoding="utf-8")
    html_file.write(page)
    html_file.close()

    file_url = f"file://{out_path}"
    webbrowser.open(file_url)

def main():
    player_dir, player_name = bm.get_player()
    score_db = os.path.join(DIR, PLAYER_FOLDER_NAME, player_dir, SCORE_DB_NAME)
    if not os.path.exists(score_db):
        print(f"Missing {score_db}")
        return

    # load song info and tables using burger_math.py
    meta, levels, insane_q_tags = bm.load_static_data()

    # calculate using burger_math.py
    plays, top, total, avg_skill, _, _ = bm.evaluate_scores(score_db, meta, levels, insane_q_tags)
    skill_str = bm.format_skill_lv(avg_skill)

    if len(plays) == 0:
        print(f"No scores found for '{player_name}'.")
        return

    # load score note count
    best_scores, note_counts = load_chart_stats(score_db, meta)

    divider_top = "=" * TERM_LINE_WIDTH
    divider_mid = "-" * TERM_LINE_WIDTH

    print(divider_top)
    print(f"{player_name} | TOP {len(top)}: {total:,.2f}{UNIT} | Skill: {skill_str}")
    print(divider_top)
    print(f"{'#':<3} {f'Wtd {UNIT}':>8} {f'Raw {UNIT}':>8} {'Diff':<13} {'Score':>7} {'M+B':>4} {'Acc':>6} {'Perf':<6} {'FC':<2} {'Title'}")
    print(divider_mid)

    shown_plays = top[:SHOW_N]
    num_shown = len(shown_plays)
    for rank_idx in range(num_shown):
        play = shown_plays[rank_idx]
        rank_num = rank_idx + 1

        val = play[0]
        clr = play[2]
        acc = play[3]
        title = play[5]
        plv = play[6]
        misses = play[11]
        term_diff = play[12]
        sha = play[14]

        tot_sc = best_scores.get(sha, 0)
        rank_weight = DECAY ** rank_idx
        wtd_val = val * rank_weight

        wtd_str = f"{wtd_val:.2f}{UNIT}"
        raw_str = f"{val:.2f}{UNIT}"
        diff_col = pad_vis(term_diff, TERM_DIFF_COL_WIDTH)
        perf_col = bm.format_skill_lv(plv, True)
        fc_col = FC_TAG.get(clr, "--")
        title_col = pad_vis(title, TERM_TITLE_COL_WIDTH)

        print(f"{rank_num:<3} {wtd_str:>8} {raw_str:>8} {diff_col} {tot_sc:>7,} {misses:>4} {acc:>5.1f}% {perf_col:<6} {fc_col:<2} {title_col}")

    # build and open the html page
    write_html(player_name, total, skill_str, plays, best_scores, note_counts, meta)

if __name__ == "__main__":
    try:
        main()
    except Exception:
        traceback.print_exc()
    finally:
        input("\nPress Enter to close...")
