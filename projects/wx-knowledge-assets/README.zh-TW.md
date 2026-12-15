# 無邪知識資產掃描工具 V1.0

[English](README.md) · OSS-002 · 公開審核候選版

以只讀方式統計本地文件、Obsidian/Markdown 知識庫及可存取的 OneNote 筆記。無需大模型 API；Graph 模式需另外授權 Microsoft Graph。

## 本地使用

安裝 Python 3.10 或以上版本，在本目錄執行：

    python scanner.py local --path "YOUR_FOLDER" --out reports/local

Windows 可雙擊 start_local.cmd。OneNote 桌面模式需要已登入且支援 COM 的桌面客戶端，先開啟所需筆記本，再執行 start_onenote.cmd 或：

    py -3 scanner.py desktop --out reports/onenote

雲端 Graph 模式需註冊自己的 Microsoft 公共客戶端應用，開啟 device code flow 並授權 Notes.Read。安裝 requirements-graph.txt 中的依賴後執行：

    py -3 scanner.py graph --client-id YOUR_CLIENT_ID --out reports/onenote-cloud

使用 --force 強制重新讀取，--max-text-mb 調整文本上限（預設 32 MiB），--delay 調整 Graph 請求間隔。

## 報告

HTML 總覽、JSON 統計、CSV 資產清單、精確正文及二進制查重、資源引用、風險和錯誤清單，以及 SQLite 緩存。掃描結果可能含私人文件名稱、路徑、標題、資源名稱與哈希，切勿公開。請把輸出存於私有目錄或已忽略的 reports/ 或 scan_output/。脫敏規則可能漏檢。

不支援 PDF/Office 二進制內文、OCR、語義查重及精確 Token 統計；OneNote 僅計可存取頁面和可見附件引用，不保證全部雲端內容。

## 驗收

    py -3 -m unittest -v test_scanner

原始六項測試已在非 Windows 環境以合成資料通過；真實 OneNote COM、Graph 及大型資料集仍待驗收。參閱 [REVIEW.md](REVIEW.md)。
