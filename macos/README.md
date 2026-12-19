# Codex Usage Tray for macOS

This guide describes **v0.6.11**, including Credit mode (a purple number after Usage is exhausted) and Google Antigravity support. Windows quota retrieval was observed successfully with Claude 2.1.266 and 2.1.291; actual Mac account/Keychain access remains unverified.

macOS 13 or later. Separate native builds are provided for **Apple Silicon (arm64)** and **Intel (x86_64)**. The UI is Japanese; quota reset labels use JST, matching the Windows edition.

1. Download the ZIP for your Mac from the [v0.6.11 release](https://github.com/zeusu-sato/codex-usage-tray/releases/tag/v0.6.11) and extract it.
2. Move **Codex Usage Tray.app** to **Applications** before enabling login startup or additional instructions. Keep the app bundle intact; its Python backend is included.
3. Open the app. The first launch shows the shared window; later launches use the menu bar. Click the Codex, Claude, or Antigravity number to open that provider. Right-click any icon for refresh and quit.
4. Install and log into your own Codex / Claude Code / Antigravity CLI `agy` client. Registered VS Code and VS Code Insiders extensions and native CLI installations are detected. If there is more than one client, use **クライアントを選ぶ…**.

The beta is **ad-hoc signed, not Developer ID signed or notarized**. If macOS blocks this downloaded app, follow Apple's [instructions for opening an app from an unidentified developer](https://support.apple.com/en-gb/102445): after checking the source and download, use **System Settings → Privacy & Security → Open Anyway**. Do not disable Gatekeeper globally. This project does not include Apple signing credentials.

## Behavior

- Three menu-bar icons show reported remaining quota; faint Codex and Claude symbols are loaded from the user's official extensions. No standalone provider logo assets are distributed. Numbers and the color outlook remain available when the local images are absent.
- New releases are checked anonymously at startup and periodically; the update button downloads and verifies the ZIP before replacing the app. If the update fails, the release page opens in the browser.
- Quota reads run every five minutes; local client/version checks run every fifteen minutes. Forecasts reuse small local histories. Routine checks do not start model inference.
- Claude Code metadata is experimental. Identified stable versions **2.1.263 or newer** may attempt the same bounded control exchange, with no exact upper version pin. Each response is validated; an incompatible response remains unknown without a prompt or AI fallback. Global five-hour and weekly windows are included; model-specific limits and extra usage are excluded. Static inspection of Windows versions 2.1.263 and 2.1.266 does not establish Mac-account or future-version compatibility; this is not a stable public API guarantee.
- Antigravity is read by starting `agy` in a hidden pty, typing `/usage`, and reading the screen text. This unofficial method can stop working when an `agy` update changes the screen; the value then stays unknown. Only `/usage`, Enter, Esc, Ctrl+C, and terminal replies are sent; no prompt is sent and no Usage is consumed. A login, setup, or folder-trust screen ends the read without typing anything, and each read is stopped after 30 seconds at most. `agy` starts in `~/Library/Application Support/CodexUsageTray/providers/antigravity/agy-workspace`; if the tab reports that setup is incomplete, run `agy` once in that folder and trust it. The email address is kept only as an HMAC identifier, screen text is not saved or logged, and `agy` credentials are not read. The Antigravity tab has no additional instructions, AI review, or version monitoring.
- Additional instructions remain OFF until separately enabled. Changed client versions stop the old instructions, but that mismatch does not itself stop compatible quota reads. There is no fixed retirement date and no promise of quota savings.
- A fresh **Yes** opens Terminal and starts the existing interactive Codex review, using the best available model and maximum supported reasoning. This consumes Codex allowance, including when reviewing Claude. No/closing the prompt keeps monitoring without AI. Terminal preserves interactive model selection when the best model cannot be determined automatically.
- **ログイン時に起動** uses macOS login-item registration. Enable it only if wanted; macOS may request confirmation in its Login Items settings. Closing the main window keeps the icons running; **終了** quits the app.

Data is stored in `~/Library/Application Support/CodexUsageTray`; Claude and Antigravity have their own `providers/claude` and `providers/antigravity` subfolders. Tokens, passwords, and raw account identifiers are not copied. Existing clients handle authentication. See [privacy documentation](../docs/PRIVACY.md).

To remove the app, turn OFF any enabled additional instructions, disable login startup, quit, and remove the app. Removing the data folder also removes local quota history and reports. If the app is moved or removed, policy guards fail closed; do not manually enable stale instructions.

## Validation and building

Both architectures use macOS GitHub runners. Native UI checks use synthetic data. Packaged-runtime checks compile account-free native metadata fixtures and run with no Python on PATH. These checks cover read-only controls, compatibility rejection, throttling, account privacy, and that unreviewed instructions cannot be enabled. Real-account Keychain access, interactive AI review, login restart, and downloaded-app Gatekeeper approval still require a user Mac; CI results do not establish those outcomes. Use the [Japanese manual checklist](MANUAL_CHECKS.ja.md) for a user Mac.

The package uses the hash-pinned Python.org CPython 3.13.15 macOS installer. `collect_notices.py` verifies its identity, dependency versions, and immutable Mach-O code sections before copying notices; it records relocated binary hashes. Run the commands in [.github/workflows/macos.yml](../.github/workflows/macos.yml) on a clean macOS build environment. The installer command is intended for disposable CI or an explicit developer setup, not app users.

## 日本語での導入

macOS 13以降が対象です。Apple Silicon（M1以降）は`macos-arm64`、Intel Macは`macos-x86_64`のZIPを選び、展開した**Codex Usage Tray.appをアプリケーションフォルダーへ移動**してください。Pythonの追加導入は不要です。

この手順はv0.6.11向けです。WindowsのClaude 2.1.266・2.1.291では残量取得の成功を確認していますが、Macの実アカウント／Keychainでの確認とは別です。

初回は共通画面を開き、以降はメニューバーに常駐します。Codex／Claude／Antigravityの数字をクリックすると、そのサービスの詳細を表示します。VS Code拡張または公式CLIを導入し、各クライアントでログインしてください。複数ある場合は「クライアントを選ぶ…」から選択します。

Antigravityは、公式CLIの`agy`を見えない疑似端末で起動し、`/usage`の画面の文字を読み取ります。非公式な読み方のため、agyの更新で画面が変わると未確認表示になることがあります。送るキーは`/usage`・Enter・Esc・Ctrl+Cと端末の応答だけで、Usageは消費しません。agyは`~/Library/Application Support/CodexUsageTray/providers/antigravity/agy-workspace`で起動します。「初期設定が済んでいません」と表示されたら、そのフォルダーでagyを一度起動し、フォルダーを信頼してください。メールアドレスは識別値だけを保存し、画面の文字は保存しません。agyの認証情報は読みません。Claudeは版を確認できた2.1.263以降の安定版で取得を試す方式です。版の上限は固定せず、毎回の応答を検証し、非互換なら未確認表示にします。旧対策の停止だけを理由に残量取得は止めず、AIによる代替取得もしません。旧版へ戻す必要はありません。

Developer ID署名・Apple公証は未実施です。起動がブロックされた場合は、配布元とファイルを確認したうえで、システム設定の「プライバシーとセキュリティ」から、このアプリを個別に許可します。[Appleの説明](https://support.apple.com/en-gb/102445)も参照してください。

「ログイン時に起動」は任意です。削除する場合は、先に追加対策とログイン時起動をOFFにし、「終了」で常駐を停止します。保存データは`~/Library/Application Support/CodexUsageTray`に残るため、不要な場合だけ別途削除してください。

Mac CIでは架空データによる両CPUの画面・同梱バックエンドを検証します。実アカウント／Keychainでの取得、Terminalでの実際のAIレビュー、ログイン後の起動、ダウンロード後のGatekeeper許可は、Mac実機での確認が残っています。
