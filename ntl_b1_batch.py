#!/usr/bin/env python3
"""批次查書單 → 國立臺灣圖書館親子資料中心「親子B1」的索書號。

用法: python3 ntl_b1_batch.py books.json results.json
books.json: [{"title": ..., "isbn": 選填, "people": [作者/繪者/譯者, 選填], "alt": [其他書名, 選填]}]

每本書的查法:
  1. 有 ISBN → ISBN 精確查詢（館方怎麼登錄就要怎麼查，10/13 碼不互通）
  2. 沒 ISBN，或 ISBN 版本不在 B1 → 書名查詢，書名正規化後要完全相同；
     有作者資料時還要作者對得上（避免撞名，例如好幾本都叫「春天來了」）
  3. 都查不到 → 模糊查詢列出候選書名，方便判斷是不是書名抄錯
"""
import html
import json
import re
import sys
import time
import unicodedata
from datetime import datetime
import urllib.error
import urllib.parse
import urllib.request

BASE = "https://cis2.ntl.edu.tw"
B1 = "親子B1"


def get(path, **params):
    url = BASE + path + ("?" + urllib.parse.urlencode(params) if params else "")
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                body = r.read().decode("utf-8")
            time.sleep(0.3)
            return body
        except (urllib.error.URLError, TimeoutError):
            if attempt == 2:
                raise
            time.sleep(3 * (attempt + 1))


def norm(s):
    # 全形轉半形、去掉空白與所有標點，只留文字數字
    return re.sub(r"[\W_]+", "", unicodedata.normalize("NFKC", s)).lower()


def isbn13_ok(isbn):
    if not re.fullmatch(r"\d{13}", isbn):
        return False
    return sum(int(c) * (1 if i % 2 == 0 else 3) for i, c in enumerate(isbn)) % 10 == 0


def search(term, field, match="phrase"):
    page = get("/search/", query_term=term, query_field=field, query_op="and",
               match_type=match, page_size=100)
    anchors = list(re.finditer(r'<a href="/detail/(\d+)/\?&seq=\d+">(.*?)</a>', page, re.S))
    records = []
    for k, m in enumerate(anchors):
        end = anchors[k + 1].start() if k + 1 < len(anchors) else m.end() + 4000
        body = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", page[m.end():end])))
        display = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", "", m.group(2)))).strip()
        pub = re.search(r"出版\s*：\s*(.*?)\s*(?:索書號|$)", body)
        records.append({"detail_id": m.group(1), "display": display,
                        "pub": pub.group(1) if pub else "", "text": display + " " + body})
    return records


def title_keys(display):
    proper = display.split(" / ")[0]
    return {norm(proper), norm(re.split(r" [:=] ", proper)[0])}


_docid, _items = {}, {}


def items_for(detail_id):
    if detail_id not in _docid:
        m = re.search(r"/ajax/detail/\?docid=(\d+)", get(f"/detail/{detail_id}/"))
        _docid[detail_id] = m.group(1) if m else None
    docid = _docid[detail_id]
    if docid and docid not in _items:
        _items[docid] = json.loads(get("/ajax/detail/", docid=docid))
    return docid, _items.get(docid, [])


def describe(record, how):
    docid, items = items_for(record["detail_id"])
    b1 = [it for it in items if (it.get("collection") or "").startswith(B1)]
    return {
        "how": how, "detail_id": record["detail_id"], "docid": docid,
        "display": record["display"], "pub": record["pub"],
        # 叢書類的書，索書號整套共用（如 815.908 2853），冊次放在 description（如 v.99）
        "b1": [{"callno": " ".join(filter(None, [it.get("callno"), it.get("description")])),
                "collection": it.get("collection", ""),
                "shelf": it.get("note_opac", ""), "barcode": it.get("barcode", ""),
                "status": it.get("postitemstatus") or it.get("itemprocessstatus") or ""}
               for it in b1],
        "elsewhere": sorted({it.get("collection") or it.get("sublibrary") or "?"
                             for it in items if it not in b1}),
    }


def lookup(book):
    found = {}
    if book.get("isbn"):
        for r in search(book["isbn"], "issn_isbn"):
            found[r["detail_id"]] = describe(r, "ISBN")

    if not any(rec["b1"] for rec in found.values()):
        targets = {norm(t) for t in [book["title"], *book.get("alt", [])]}
        people = [norm(p) for p in book.get("people", [])]
        for query in [book["title"], *book.get("alt", [])]:
            for r in search(query, "title"):
                if r["detail_id"] in found or not (title_keys(r["display"]) & targets):
                    continue
                if people and not any(p in norm(r["text"]) for p in people):
                    continue
                found[r["detail_id"]] = describe(r, "書名+作者" if people else "書名")

    result = {**book, "records": list(found.values())}
    if not found:
        result["suggestions"] = [r["display"] for r in search(book["title"], "title", "fuzzy")[:5]]
    return result


def main(src, dst):
    books = json.load(open(src, encoding="utf-8"))
    for b in books:
        if b.get("isbn") and not isbn13_ok(b["isbn"]):
            print(f"⚠️  ISBN 檢查碼不對，可能抄錯: {b['title']} {b['isbn']}", file=sys.stderr)
    # 查詢時間存在檔案裡（build.py 會印在清單上），不靠檔案的修改時間：git 不保留修改時間
    queried_at = datetime.now().isoformat(timespec="seconds")
    results = []
    for i, book in enumerate(books, 1):
        res = lookup(book)
        n_b1 = sum(len(r["b1"]) for r in res["records"])
        print(f"[{i:2}/{len(books)}] {book['title']}: {len(res['records'])} 筆書目, B1 {n_b1} 冊",
              file=sys.stderr)
        results.append(res)
        json.dump({"queried_at": queried_at, "results": results}, open(dst, "w", encoding="utf-8"),
                  ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main(*sys.argv[1:3])
