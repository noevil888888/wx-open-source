# 無邪本地 MCP 接入工具

OSS-001 · 由 Windows V1.1 改造 · 公開審核候選版 · [English](README.md)

這是 Windows 上現有 Tunnel Client 的持久化部署、啟停與診斷腳本，目前以 Google Stitch 為接入案例。不是 Tunnel Client 本體，也不是通用 MCP 服務器。

使用自己的可信任 tunnel-client.exe、已註冊的 Tunnel ID、OpenAI Runtime API Key 和 Google Stitch API Key。程式在本機詢問配置，憑證透過 Windows DPAPI 保護；不得分享密鑰或備份。排程在同一使用者登入 Windows 後啟動，而非開機前服務。

先閱讀腳本、備份並停止自己的專用舊實例，再在 Windows PowerShell 執行：

    .\WX-MCP.ps1 -Mode Install
    .\WX-MCP.ps1 -Mode Status

其他模式為 Start / Stop。排程、端點、工具發現和重啟必須在測試環境實際驗收。狀態正常不等於 ChatGPT 實際工具調用成功。不要變更組織安全策略，也不要公開 settings.json、CLIXML、stitch.yaml、日誌或備份。

Stitch V2 是獨立的實驗性兼容模組，見 [stitch/README.md](stitch/README.md)。當前公開版本尚未在 Windows 實機執行，請勿直接覆蓋正在使用的安裝。
