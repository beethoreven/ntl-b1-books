# 童書館藏查詢（ntl-b1-books）

0–3 歲推薦圖書在國立臺灣圖書館親子資料中心 B1 的索書號：照書單向館藏查詢系統（cis2.ntl.edu.tw）查出每本書的索書號、櫃位與館藏狀態，整理成照書架順序排好的找書清單。

這個 repo 只放程式與查詢結果，沒有架設成網站：取得圖書館授權之前，不公開提供查詢服務。

- 分享頁面（Artifact）：https://claude.ai/artifact/8qVWL3gR9sQoyjbbQtbEug
- Markdown 清單：`ntl_b1_list.md`

## 需要的工具

Python 3（版本見 `.python-version`），只用標準函式庫，不用安裝套件。

## 更新

1. `python3 ntl_b1_batch.py books.json results.json`：重新查詢館藏（約 3 分鐘）
2. `python3 build.py`：產生 `ntl_b1_list.md` 和 `page.html`
3. 請 Claude 把 `page.html` 發布到上面那個 Artifact 網址（帶 `url` 更新，不要開新的）

## 檔案

- `books.json`：書單（書名、ISBN、作者）；要加書就加在這裡
- `ntl_b1_batch.py`：查詢腳本，使用新版館藏查詢 cis2.ntl.edu.tw
- `results.json`：查詢結果；`queried_at` 是查詢時間，會印在清單上
- `build.py`：產生清單；人工查證過的補充說明寫在 `NOTES`
- `ntl_b1_list.md`、`page.html`：`build.py` 產生的清單
