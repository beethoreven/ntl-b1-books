#!/usr/bin/env python3
"""把查詢結果整理成找書清單。

  python3 ntl_b1_batch.py books.json results.json   # 重新查詢館藏（約 3 分鐘）
  python3 build.py                                   # 產生 ntl_b1_list.md 和 page.html

page.html 是分享用 Artifact 的內容，重新產生後請 Claude 發布到原本的網址。
"""
import html
import json
import os
import re
from datetime import datetime
from decimal import Decimal, InvalidOperation

HERE = os.path.dirname(os.path.abspath(__file__))
RESULTS = os.path.join(HERE, "results.json")
MD_OUT = os.path.join(HERE, "ntl_b1_list.md")
HTML_OUT = os.path.join(HERE, "page.html")
CIS2 = "https://cis2.ntl.edu.tw"

# 人工查證過、系統資料看不出來的補充說明；該書 B1 有館藏後就不會顯示
NOTES = {
    "春天來了": ("書單上的 2024 年版（五味太郎文．圖，上誼文化，ISBN 9789577627773）館內沒有。"
                 "1998 年版（523.11 1643 87）的完整書目頁雖然列了 2 冊在 B1 中文繪本，"
                 "但這兩冊都不在目前的館藏清單裡，應該已經註銷或遺失；目前只剩視障資料中心（一樓雙視圖書區）1 冊。"),
}

# (系統狀態, 縮寫, 樣式)
STATUS = [("在書架上", "架上", "ok"), ("展示中", "展示", "show"), ("借出", "借出", "out"),
          ("歸還待上架", "待上架", "wait"), ("預約待取中", "待取", "wait"), ("館務用", "館務", "out")]
AREA_CLASS = {"B1中文繪本": "pic", "B1中文8類": "cls8"}


def callno_key(call):
    # 分類號當小數比（523.16 < 523.2），其餘段落數字照數值、文字照字母
    key = []
    for i, tok in enumerate(call.split()):
        if i == 0:
            try:
                key.append((0, Decimal(tok)))
                continue
            except InvalidOperation:
                pass
        key.append((1, tuple((0, int(p), "") if p.isdigit() else (1, 0, p)
                             for p in re.findall(r"\d+|\D+", tok))))
    return key


def year(pub):
    m = re.search(r"(\d{4})\s*\[民", pub) or re.search(r"(\d{4})", pub)
    return m.group(1) if m else "?"


def status_counts(items):
    counts = {}
    for it in items:
        kind = "借出" if re.match(r"\d{8} ", it["status"]) else (it["status"] or "未知")
        counts[kind] = counts.get(kind, 0) + 1
    known = {name for name, _, _ in STATUS}
    out = [(short, counts[name], cls) for name, short, cls in STATUS if name in counts]
    return out + [(name, n, "out") for name, n in counts.items() if name not in known]


def collect(results):
    rows, not_b1, missing = [], [], []
    for r in results:
        if not r["records"]:
            missing.append(r)
            continue
        with_b1 = [x for x in r["records"] if x["b1"]]
        if not with_b1:
            not_b1.append(r)
            continue
        for x in with_b1:
            by_call = {}
            for it in x["b1"]:
                by_call.setdefault(it["callno"], []).append(it)
            for call, items in by_call.items():
                areas = {}
                for it in items:
                    shelves = areas.setdefault(it["collection"].replace("親子", ""), [])
                    if it["shelf"] and it["shelf"] not in shelves:
                        shelves.append(it["shelf"])
                rows.append({
                    "call": call, "title": r["title"], "detail_id": x["detail_id"], "areas": areas,
                    "edition": f"館藏是 {year(x['pub'])} 年版" if r.get("isbn") and x["how"] != "ISBN" else "",
                    "status": status_counts(items),
                })
    rows.sort(key=lambda row: callno_key(row["call"]))
    return rows, not_b1, missing


def not_b1_note(r):
    if r["title"] in NOTES:
        return NOTES[r["title"]]
    where = sorted({w for x in r["records"] for w in x["elsewhere"]})
    return "館內有這本書，但 B1 目前沒有館藏" + (f"（在：{'、'.join(where)}）" if where else "") + "。"


def build_md(rows, not_b1, missing, d):
    lines = [
        "# 親子資料中心 B1 索書號：0-3 歲推薦圖書", "",
        "- 書單：0-3 歲推薦圖書（p.40–56）與 QR code 頁",
        f"- 查詢來源：國立臺灣圖書館館藏查詢 {CIS2}",
        f"- 狀態欄是 {d.year}/{d.month}/{d.day} 查詢當下的狀況，之後會變", "",
        f"| # | 索書號 | 書名 | B1 位置（櫃位） | {d.month}/{d.day} 狀態 |",
        "|---|---|---|---|---|",
    ]
    for i, row in enumerate(rows, 1):
        title = row["title"] + (f"（{row['edition']}）" if row["edition"] else "")
        loc = "／".join(f"{a} {'、'.join(s)}".strip() for a, s in row["areas"].items())
        status = "・".join(f"{short}{n}" for short, n, _ in row["status"])
        lines.append(f"| {i} | `{row['call']}` | {title} | {loc} | {status} |")
    lines += [
        "", "狀態縮寫：架上＝在書架上、展示＝展示中、借出＝借出中、待上架＝歸還待上架、待取＝預約待取中、館務＝館務用", "",
        "## 注意", "",
        "- **叢書（系列書）要看最後的冊次。** 例如 `815.908 2853` 是整套共用的號碼，要靠 `v.92`、`v.96`、`v.99` 分辨是哪一本。",
        "- **標「館藏是 XXXX 年版」的**，書單上那個 ISBN 的版本館內沒有，B1 放的是舊版。",
        "- **完整書目頁的「館藏」欄會列出已經不在館的舊冊。** 要確認現在有沒有書，要看館藏狀態頁："
        "舊版完整書目頁上方的「全部館藏」、查詢結果列表上「親子資料中心( 4/ 0)」這類連結，或新版詳目頁的「館藏資訊」。",
    ]
    if not_b1:
        lines += ["", "## 館內有，但不在 B1", ""] + [f"- **{r['title']}**：{not_b1_note(r)}" for r in not_b1]
    if missing:
        lines += ["", "## 館內查無", ""] + [f"- {r['title']}" for r in missing]
    return "\n".join(lines) + "\n"


PAGE_HEAD = """<title>童書館藏查詢</title>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=IBM+Plex+Mono:wght@500;600&family=LXGW+WenKai+TC:wght@700&family=Noto+Sans+TC:wght@400;500;700&display=swap">
<style>
:root {
  --bg: #F2F4F7;
  --surface: #FFFFFF;
  --ink: #18222C;
  --muted: #5A6672;
  --line: #DEE3E9;
  --accent: #1E5AA0;
  --label: #FFFFFF;
  --label-edge: #C5CED8;
  --pic: #D89A12;
  --cls8: #2F8A72;
  --other: #8793A0;
  --pic-ink: #7A5200;
  --pic-bg: #FAEFD4;
  --cls8-ink: #1D5E4D;
  --cls8-bg: #DDF0E9;
  --ok-ink: #17683F;
  --ok-bg: #DCF1E5;
  --show-ink: #22558F;
  --show-bg: #E1EBF7;
  --out-ink: #5F6A75;
  --out-bg: #EAEDF1;
  --wait-ink: #8A5200;
  --wait-bg: #F9E9CF;
}
@media (prefers-color-scheme: dark) {
  :root:not([data-theme="light"]) {
    --bg: #0D1318;
    --surface: #141C23;
    --ink: #E3E9EF;
    --muted: #95A2AE;
    --line: #25303A;
    --accent: #8AB8F0;
    --label: #0F161C;
    --label-edge: #3A4755;
    --pic: #E3AE3A;
    --cls8: #4FB794;
    --other: #7D8995;
    --pic-ink: #F0C66A;
    --pic-bg: #33280F;
    --cls8-ink: #74D2B1;
    --cls8-bg: #12302A;
    --ok-ink: #79D6A2;
    --ok-bg: #122D20;
    --show-ink: #93BDF0;
    --show-bg: #15263A;
    --out-ink: #A7B1BB;
    --out-bg: #212A33;
    --wait-ink: #F2B866;
    --wait-bg: #36270F;
  }
}
:root[data-theme="dark"] {
  --bg: #0D1318;
  --surface: #141C23;
  --ink: #E3E9EF;
  --muted: #95A2AE;
  --line: #25303A;
  --accent: #8AB8F0;
  --label: #0F161C;
  --label-edge: #3A4755;
  --pic: #E3AE3A;
  --cls8: #4FB794;
  --other: #7D8995;
  --pic-ink: #F0C66A;
  --pic-bg: #33280F;
  --cls8-ink: #74D2B1;
  --cls8-bg: #12302A;
  --ok-ink: #79D6A2;
  --ok-bg: #122D20;
  --show-ink: #93BDF0;
  --show-bg: #15263A;
  --out-ink: #A7B1BB;
  --out-bg: #212A33;
  --wait-ink: #F2B866;
  --wait-bg: #36270F;
}
body {
  background: var(--bg);
  color: var(--ink);
  font-family: "Noto Sans TC", "PingFang TC", "Heiti TC", "Microsoft JhengHei", system-ui, sans-serif;
  font-size: 15px;
  line-height: 1.65;
}
.wrap { max-width: 720px; margin-inline: auto; padding-inline: 16px; padding-block: 32px 56px; display: grid; gap: 28px; }
@media (min-width: 640px) { .wrap { padding-inline: 24px; } }
.kai { font-family: "LXGW WenKai TC", "Kaiti TC", "BiauKai", "DFKai-SB", serif; font-weight: 700; }
.mono { font-family: "IBM Plex Mono", ui-monospace, "SF Mono", Menlo, Consolas, monospace; font-variant-numeric: tabular-nums; }

.head { display: grid; gap: 10px; }
.eyebrow { margin: 0; font-size: 13px; font-weight: 500; letter-spacing: .08em; color: var(--muted); }
h1 { margin: 0; font-size: clamp(28px, 7vw, 40px); line-height: 1.2; letter-spacing: .02em; text-wrap: balance; }
.lede { margin: 0; max-width: 36em; }

.anatomy { margin: 0; display: grid; grid-template-columns: auto minmax(0, 1fr); gap: 14px 18px; align-items: start; }
.anatomy .parts { list-style: none; margin: 0; padding: 13px 0 0; font-size: 13px; line-height: 22px; color: var(--muted); }
.anatomy .notes { grid-column: 1 / -1; margin: 0; padding-left: 1.2em; display: grid; gap: 4px; font-size: 14px; color: var(--muted); }
.swatch { display: inline-block; width: .9em; height: .9em; border-radius: 2px; vertical-align: -1px; margin-right: 4px; }
.swatch.pic { background: var(--pic); }
.swatch.cls8 { background: var(--cls8); }
code { font-family: "IBM Plex Mono", ui-monospace, Menlo, monospace; font-size: .92em; }

.panel { background: var(--surface); border: 1px solid var(--line); border-radius: 12px; padding-inline: 16px; }
.shelf { list-style: none; margin: 0; padding: 0; }
.book { display: grid; grid-template-columns: 6.75rem minmax(0, 1fr); gap: 16px; padding-block: 16px; align-items: start; }
.book + .book { border-top: 1px solid var(--line); }
@media (max-width: 400px) { .book { grid-template-columns: 6rem minmax(0, 1fr); gap: 12px; } }

.spine {
  position: relative; overflow: hidden;
  display: flex; flex-direction: column; align-items: center;
  width: 6.75rem; max-width: 100%; box-sizing: border-box;
  padding: 13px 6px 9px;
  background: var(--label); color: var(--ink);
  border: 1px solid var(--label-edge); border-radius: 4px;
  font-weight: 600; font-size: 14px; line-height: 22px;
}
.book .spine { width: 100%; }
.spine::before { content: ""; position: absolute; inset: 0 0 auto 0; height: 5px; background: var(--band, var(--other)); }
.spine span { white-space: nowrap; }

.info { display: grid; gap: 6px; min-width: 0; }
.title { margin: 0; font-size: 19px; line-height: 1.35; text-wrap: balance; }
.edition { justify-self: start; font-size: 12.5px; color: var(--wait-ink); background: var(--wait-bg); padding: 1px 8px; border-radius: 999px; }
.where { display: flex; flex-wrap: wrap; gap: 6px 14px; font-size: 13px; color: var(--muted); }
.where-item { display: inline-flex; align-items: center; gap: 6px; }
.area { font-size: 12.5px; font-weight: 700; padding: 1px 8px; border-radius: 4px; }
.area.pic { color: var(--pic-ink); background: var(--pic-bg); }
.area.cls8 { color: var(--cls8-ink); background: var(--cls8-bg); }
.area.other { color: var(--out-ink); background: var(--out-bg); }
.status { display: flex; flex-wrap: wrap; align-items: center; gap: 6px; }
.st { font-size: 12.5px; padding: 1px 8px; border-radius: 999px; white-space: nowrap; font-variant-numeric: tabular-nums; }
.st.ok { color: var(--ok-ink); background: var(--ok-bg); font-weight: 700; }
.st.show { color: var(--show-ink); background: var(--show-bg); }
.st.out { color: var(--out-ink); background: var(--out-bg); }
.st.wait { color: var(--wait-ink); background: var(--wait-bg); }
.live { margin-left: auto; font-size: 13px; color: var(--accent); text-decoration: none; white-space: nowrap; }
.live:hover { text-decoration: underline; }
a:focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; border-radius: 3px; }

.aside { display: grid; gap: 24px; }
.aside h2 { margin: 0 0 8px; font-size: 16px; font-weight: 700; }
.aside .count { color: var(--muted); font-weight: 500; }
.not-b1 { margin: 0; padding: 0; list-style: none; display: grid; gap: 10px; }
.not-b1 .title { font-size: 17px; }
.not-b1 p { margin: 2px 0 0; font-size: 14px; color: var(--muted); max-width: 40em; }
.missing { margin: 0; padding: 0; list-style: none; display: flex; flex-wrap: wrap; gap: 8px; }
.missing li { font-size: 16px; padding: 2px 10px; border: 1px dashed var(--label-edge); border-radius: 6px; color: var(--muted); }
footer { font-size: 12.5px; color: var(--muted); border-top: 1px solid var(--line); padding-top: 16px; }
footer p { margin: 0; max-width: 44em; }
</style>
"""


def spine(call, band):
    parts = "".join(f"<span>{html.escape(p)}</span>" for p in call.split())
    return (f'<div class="spine mono" style="--band: {band}" role="img" '
            f'aria-label="索書號 {html.escape(call)}">{parts}</div>')


def build_html(rows, not_b1, missing, d):
    e = html.escape
    books_in_b1 = len({row["title"] for row in rows})
    on_shelf = len({row["title"] for row in rows if any(cls == "ok" for _, _, cls in row["status"])})

    items = []
    for row in rows:
        classes = [AREA_CLASS.get(a, "other") for a in row["areas"]]
        if len(classes) == 1:
            band = f"var(--{classes[0]})"
        else:
            step = 100 / len(classes)
            band = "linear-gradient(90deg, " + ", ".join(
                f"var(--{c}) {i * step:g}% {(i + 1) * step:g}%" for i, c in enumerate(classes)) + ")"
        where = "".join(
            f'<span class="where-item"><span class="area {AREA_CLASS.get(a, "other")}">{e(a.replace("B1", ""))}</span>'
            f'<span class="mono">{e("・".join(s))}</span></span>' for a, s in row["areas"].items())
        chips = "".join(f'<span class="st {cls}">{e(short)} {n}</span>' for short, n, cls in row["status"])
        edition = f'<span class="edition">{e(row["edition"])}</span>' if row["edition"] else ""
        items.append(
            f'<li class="book">{spine(row["call"], band)}<div class="info">'
            f'<h3 class="title kai">{e(row["title"])}</h3>{edition}'
            f'<div class="where">{where}</div>'
            f'<div class="status">{chips}<a class="live" href="{CIS2}/detail/{row["detail_id"]}/" '
            f'target="_blank" rel="noopener noreferrer">即時館藏 ↗</a></div></div></li>')

    extra = []
    if not_b1:
        extra.append(
            f'<section><h2>館內有，但不在 B1 <span class="count">{len(not_b1)} 本</span></h2><ul class="not-b1">'
            + "".join(f'<li><h3 class="title kai">{e(r["title"])}</h3><p>{e(not_b1_note(r))}</p></li>' for r in not_b1)
            + "</ul></section>")
    if missing:
        extra.append(
            f'<section><h2>館內查無 <span class="count">{len(missing)} 本</span></h2><ul class="missing">'
            + "".join(f'<li class="kai">{e(r["title"])}</li>' for r in missing)
            + "</ul></section>")

    date = f"{d.year}/{d.month}/{d.day}"
    return PAGE_HEAD + f"""
<main class="wrap">
  <header class="head">
    <p class="eyebrow">親子資料中心 B1</p>
    <h1 class="kai">0–3 歲推薦圖書找書清單</h1>
    <p class="lede">{books_in_b1} 本書在 B1，照索書號排好了，就是書架上的順序。{d.month}/{d.day} 查詢時，其中 {on_shelf} 本有書在架上。</p>
  </header>

  <figure class="anatomy">
    {spine("861.59 3346 74", "var(--cls8)")}
    <ol class="parts"><li>分類號</li><li>著者號</li><li>出版年（民國）</li></ol>
    <ul class="notes">
      <li>號碼跟書背上的貼紙一樣，由上往下對。</li>
      <li>叢書（系列書）上面的號碼整套共用，要看最下面的冊次，例如 <code>v.92</code>。</li>
      <li>標籤上方的色條代表區域：<span class="swatch pic"></span>中文繪本　<span class="swatch cls8"></span>中文8類</li>
      <li>狀態是 {d.month}/{d.day} 的紀錄；到現場可以點「即時館藏」看最新狀況。</li>
    </ul>
  </figure>

  <section class="panel" aria-label="B1 書單">
    <ol class="shelf">{"".join(items)}</ol>
  </section>

  <div class="aside">{"".join(extra)}</div>

  <footer><p>個人整理的找書清單，不是圖書館的官方頁面。館藏資料取自國立臺灣圖書館館藏查詢系統，查詢時間 {date}。</p></footer>
</main>
"""


def main():
    data = json.load(open(RESULTS, encoding="utf-8"))
    results = data["results"]
    queried = datetime.fromisoformat(data["queried_at"])
    rows, not_b1, missing = collect(results)
    with open(MD_OUT, "w", encoding="utf-8") as f:
        f.write(build_md(rows, not_b1, missing, queried))
    with open(HTML_OUT, "w", encoding="utf-8") as f:
        f.write(build_html(rows, not_b1, missing, queried))
    print(f"{len(rows)} 個索書號、不在 B1 {len(not_b1)} 本、查無 {len(missing)} 本 → {MD_OUT}, {HTML_OUT}")


if __name__ == "__main__":
    main()
