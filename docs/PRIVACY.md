# Privacy / プライバシー

The experimental Linux source UI uses the same shared metadata backend and provider data separation. State is stored under `${XDG_DATA_HOME:-$HOME/.local/share}/CodexUsageTray`; relative XDG paths use the default. The Linux UI exposes quota reads, client selection, and version monitoring only, and does not support Antigravity. See the [Linux guide](../linux/README.ja.md).
Linux 試作版も共通の取得処理と製品別保存先を使います。保存先は `${XDG_DATA_HOME:-$HOME/.local/share}/CodexUsageTray`（相対 XDG パスは既定値に戻します）です。Linux UI は残量取得・クライアント選択・バージョン監視に対応し、Antigravity には対応しません。[Linux の説明](../linux/README.ja.md)もご覧ください。

This document describes **v0.6.11**, including experimental Claude Code support, Credit mode, and Google Antigravity support. This is an independent local Windows and macOS application with no project-operated telemetry or analytics endpoint. The only recurring connection the app itself makes is the anonymous release check described below.

## Routine operation

The app launches your installed Codex app server to read quota metadata with `account/rateLimits/read`, after the protocol initialization handshake. The app does not start a conversation or inference turn for quota checks. The installed Codex process may contact its service to obtain that metadata. Local version checks inspect the selected installation without web searches or AI. The API used is described in the [official app-server documentation](https://learn.chatgpt.com/docs/app-server#6-rate-limits-chatgpt).

The app does not parse, copy, or request your authentication tokens, passwords, or account credentials. It does not implement its own login or ask you to paste a token. Codex handles authentication through your existing installation. Codex's own network, logging, retention, and telemetry settings remain applicable; “no app analytics” does not mean that Codex operates offline.

### Claude metadata

The installed Claude Code process handles its existing authentication and the network request for usage metadata. Identified stable versions **2.1.263 or newer** may attempt the metadata exchange, without an exact upper version pin. The adapter sends only `initialize` and `get_usage` controls, requesting that local transcript analysis be skipped. It sends no user message or prompt, reads no credential files, and does not call a separate HTTP endpoint. Output size, message count, and time are bounded, and the metadata process is cleaned up afterward. Each response must satisfy the supported schema; incompatible responses remain unknown and never trigger an AI fallback. The internal interface is experimental, without a stable public API guarantee.

The **2.1.263 and 2.1.266 Windows binaries** were statically inspected for this control path; this does not establish compatibility with every future version or Mac account. On November 1, v0.5.1 retrieved Claude weekly quota with a real account on an M1 Mac, but the value has not yet been compared with claude.ai. The process uses safe mode, empty user/project setting sources, no tools, and disabled browser integration and session persistence. Inherited VS Code integration hints are removed. Claude still manages its own authentication and may apply administrator-managed settings, including managed hooks under safe mode, as described in its [CLI reference](https://code.claude.com/docs/en/cli-reference). A changed client version still stops old additional instructions; that policy decision does not itself stop compatible metadata reads.

Global five-hour and weekly quota amounts, reset times, up to four sanitized model-scoped names and quota amounts and reset times, and the four extra-usage fields described below leave the adapter, with an optional pseudonymous account scope. The scope is HMAC-SHA256 of bounded account email and, when present, organization, API-provider and token-source **metadata**, using an app-generated 32-byte random salt. Raw account fields are processed only in memory and are not returned, logged, or saved. Token-source metadata describes the authentication source; it is not an authentication token. The salt is local app data, not a provider credential. Missing or invalid account identity prevents history-based forecasting.

### Antigravity

`agy` has no public way to report quota. The app starts the installed official Antigravity CLI `agy` in a hidden pseudoterminal, ConPTY on Windows and a pty on macOS, in the app's own `providers\antigravity\agy-workspace` folder. It types `/usage` and reads the text on that screen. This is an unofficial method; an `agy` update that changes the screen leaves the value unknown. The only keys sent are `/usage`, Enter, Esc, Ctrl+C, and terminal replies such as the cursor position. Enter is sent only after `/usage` is recognized as the first command suggestion. No prompt is sent and no Usage is consumed. If a login, first-run setup, or folder-trust screen appears, nothing is typed and the read fails. Esc and Ctrl+C close `agy` afterward; a read is stopped after 30 seconds at most.

The app does not read `agy` credentials or settings files. The email address shown on the screen is turned in memory into an HMAC-SHA256 identifier with the local random salt and then discarded. Screen text is neither saved nor logged. The quota cache keeps the Gemini and Claude/GPT five-hour and weekly percentages and reset times, the salt, the identifier, and bounded Gemini history for forecasts. `agy` itself handles its login, networking, and logging under its own settings.

The tray icons may read symbol images from installed official VS Code / Insiders extensions. Images are rendered at 18% opacity, are not uploaded or bundled, and can be absent without preventing numeric quota display. The Antigravity icon uses no symbol image.

## Local storage

The default data directory is `%LOCALAPPDATA%\CodexUsageTray`. A custom `--data-dir` keeps the same kinds of files at the chosen path.

Codex retains that directory, Claude uses its `providers\claude` subdirectory, and Antigravity uses `providers\antigravity`. Client selection, quota cache, review records, and policy state are separate. The Claude quota cache additionally holds the random scope salt, HMAC identifier, and a local transport revision used to retry a previously blocked read after an app update; changed scope restarts history. This is pseudonymization, not encryption or guaranteed anonymity.

| Data | Purpose |
| --- | --- |
| Selected client installation, local paths, version and identity reference | Detect the intended client and later changes. Paths can contain your computer's username. |
| Minimal quota snapshot, reset times, fetch timestamps, coarse failure state | Display reported allowance and distinguish current from previous data. |
| Up to 24 hours of timestamp/remaining-percentage pairs, at most 289 per quota window | Estimate whether the observed pace will last until reset. Stored only in the existing quota cache; no prompts or activity contents are collected. |
| Notification signatures and review decisions | Avoid repeating the same notification or automatically starting a declined review. |
| Review requests, reports, evidence, and optional proposals | Let you inspect an explicitly requested AI review and decide whether to enable its proposal. |
| Policy state and instruction-file backups | Apply and remove only the app's owned instructions; preserve the previous file content. |
| Lock files and process identity records | Coordinate local operations and prevent duplicate review runs. |

Files are ordinary local files protected by your operating system account's filesystem permissions; the app does not add encryption. Reports may contain environment details. A backup of `AGENTS.md` can contain your entire pre-existing private instructions. Review those files before sharing them. State, credentials, personal reports, and private backups are not shipped in the source repository or release ZIP.

If you enable login startup, the app also creates its own per-user Startup shortcut. If you enable a reviewed proposal, it writes its owned block to the global Codex `AGENTS.md`, using `CODEX_HOME` when set. Those are separate from the data directory.

The Claude switch instead targets global `CLAUDE.md` under `%USERPROFILE%\.claude`, or `CLAUDE_CONFIG_DIR` when set. Its backup can likewise contain the entire previous file. Enabling one provider's proposal does not enable the other's.

## Checking for new versions (Windows and Mac)

The Windows and Mac apps send an anonymous GET to `https://api.github.com/repos/zeusu-sato/codex-usage-tray/releases` about 15 seconds after start, every 24 hours after that, and when the window is opened if at least 10 minutes have passed since the last check. The request carries no credentials, cookies, email address, quota, or identifier, and its User-Agent is just `CodexUsageTray`. As with any connection, GitHub receives your IP address and handles it under its own policies. When a newer version exists, the menu and window show **v… にアップデート**. On Windows, clicking it downloads the installer and the release's `SHA256SUMS.txt` from GitHub; the installer runs only if its SHA256 matches. On Mac, clicking it downloads the ZIP and checks its SHA256 and bundle identity before replacing the app. If the update fails, the release page opens in the browser. Nothing is updated automatically. The Linux edition does not perform this check.

## Only an explicit Yes starts AI

Version changes can open a confirmation, but **No, Escape, and closing that confirmation do not invoke AI**. A direct **Yes** prepares a short-lived request and opens a visible Codex review console. Before inference, the runner reads available-model metadata with `model/list`; uncertain model or reasoning-effort selection requires your choice in that console.

The review itself is an AI task. Its prompt, selected client context, and any material that the review reads can be processed by Codex under your existing account. The review may research official sources and uses your Codex allowance. It uses a `workspace-write` sandbox scoped to the review folder and retains existing approval controls. This is separate from routine quota/version polling, which performs no AI inference or online research; the app's only recurring connection of its own is the anonymous release check.

**Reviewing Claude Code also runs through Codex and consumes Codex allowance only after Yes**. The confirmation identifies that distinction. It uses the same best-available-model and maximum-supported-reasoning selection flow; uncertain selection requires a choice before inference. Monitoring Claude does not require an AI review.

Reading a completed report or switching an existing proposal on/off does not itself start another AI review. Enabling a proposal is a separate explicit action after the report is available.

## macOS-specific storage and launch behavior

The Mac edition stores state under `~/Library/Application Support/CodexUsageTray`, with the same isolated `providers/claude` and `providers/antigravity` subtrees. A local instance lock prevents duplicate menu-bar monitors. Optional login startup uses macOS `SMAppService`, not a Windows Startup shortcut. User-facing state and ordinary quota checks retain the same no-inference boundary.

After an explicit Yes, a private executable `.command` launcher is placed inside that approved review's local folder and opened in Terminal. It contains literal, quoted paths and arguments, not credentials, and preserves the interactive review/model-selection flow. macOS clients handle their own existing authentication, which may involve Keychain; this app does not read or copy Keychain entries.

## Removal and sharing

Turn off an enabled policy and login startup, then exit the app before deleting its installation. Uninstalling the Windows installer version from **Settings → Apps** also removes the app's own Startup shortcut, but leaves the data directory. Local reports and backups remain in the data directory until you remove them yourself. Keep any backups you need. If the app's AGENTS block was edited manually, automatic removal protects the edited text; inspect it yourself before deleting related state.

For a public bug report, prefer the app version, operating-system version, selected client type/version, a redacted error message, and reproduction steps. Do not attach your data directory, Codex auth files, private AGENTS contents, or full AI review sessions. Demo screenshots should use fixture data and be labeled **Demo**.

## 日本語

Claude Codeの試験対応、Creditモード、Google Antigravity対応を含む**v0.6.11**について説明しています。

このアプリ独自のアクセス解析やテレメトリー送信先はありません。定期的な残量取得は、インストール済みCodexを通して公式の`account/rateLimits/read`を呼びます。AIの会話・推論ターンは開始しませんが、残量を取得するCodex自身はサービスと通信する場合があります。バージョン確認はローカル処理です。アプリ自身の定期的な通信は、次に示す匿名のリリース確認だけです。

Claude対応は、版を確認できた**2.1.263以降の安定版**で内部`initialize` / `get_usage`制御だけを試し、版の上限は固定しません。ローカル会話履歴の分析を省略するよう指定し、プロンプト・ユーザーメッセージは送りません。毎回の応答を検証し、非互換なら未確認表示にして、AIによる代替取得はしません。認証はClaude自身が扱い、アプリは認証ファイルを読まず、独自のHTTP取得も行いません。出力・時間に上限を設け、終了時に取得用プロセスを片付けます。安定した公開APIではありません。

公式Windows版2.1.263・2.1.266の該当処理を静的に確認していますが、すべての将来版やMacの実アカウントでの動作を保証するものではありません。11月1日にM1 Macの実アカウントでv0.5.1によるClaudeの週間枠の残量取得を確認しましたが、claude.aiの値との一致は未確認です。取得用プロセスはsafe modeで起動し、ユーザー・プロジェクト設定、ツール、ブラウザー連携、セッション保存を無効にして、継承したVS Code連携用の環境変数を除きます。ただしClaude自身の認証や管理者設定は適用され、safe modeでも管理者設定のhookは動作し得ます。[公式CLI仕様](https://code.claude.com/docs/en/cli-reference)に従う範囲です。クライアント更新で旧追加対策は停止しますが、その判定だけで互換性のある残量取得を止めることはありません。

Claudeでは全体の5時間枠・週間枠と追加利用の4フィールドを取得し、メールと任意の組織・API提供元・認証元のメタデータから、メモリー上でHMAC-SHA256の識別値を作ります。アプリが生成した32バイトのランダムsaltを使い、**アカウント情報の原文は返却・ログ出力・保存しません**。認証元の名称はトークンそのものではありません。saltも認証情報ではなく、ローカル生成データです。識別できない場合は履歴からの予測を行いません。

Antigravityには残量を返す公開の仕組みがありません。そのため、インストール済みの公式CLIの`agy`を、WindowsではConPTY、Macではptyによる見えない疑似端末で、アプリ専用の`providers\antigravity\agy-workspace`フォルダーから起動します。`/usage`と入力し、表示された画面の文字を読み取ります。非公式な読み方のため、agyの更新で画面が変わると未確認表示になります。送るキーは`/usage`・Enter・Esc・Ctrl+Cと、カーソル位置などの端末の応答だけです。Enterは`/usage`がコマンド候補の先頭に出たときだけ送ります。プロンプトは送らず、Usageを消費しません。ログイン画面・初回設定・フォルダー信頼の確認が出たときは何も入力せず、取得失敗として扱います。読み取り後はEscとCtrl+Cで終了し、30秒を超えると強制終了します。

agyの認証情報や設定ファイルは読みません。画面のメールアドレスは、ローカルのsaltを使ってメモリー上でHMAC-SHA256の識別値に変え、原文は捨てます。画面の文字は保存もログ出力もしません。残量キャッシュには、GeminiとClaude/GPTの5時間枠・週間枠の残量とリセット時刻、salt、識別値、予測用のGeminiの上限付き履歴を保存します。agy自身の認証・通信・記録はagyの設定に従います。保存先は`providers\antigravity`です。

消費ペースの概算には、既存の5分ごとの取得結果から、各利用枠について最大24時間・289点の時刻と残量だけを保存します。保存先は既存の残量キャッシュです。AI推論、追加の通信、会話内容や作業内容の収集は行いません。

アプリはパスワードや認証トークンを読み取り・コピーせず、ログインも実装しません。既存のCodexが認証を扱い、Codex自身の通信・ログ・データ設定が適用されます。

`%LOCALAPPDATA%\CodexUsageTray`には、対象Codexと監視基準、最小限の残量・時刻、通知への回答、AIレビューの依頼・報告書・根拠・候補、対策状態、操作を調整する記録を保存します。パスにWindowsユーザー名が含まれる場合があります。AGENTSのバックアップには変更前の個人の指示が丸ごと含まれるため、公開しないでください。通常のローカルファイルであり、アプリ独自の暗号化はありません。個人データや認証情報を配布ZIPに同梱しません。

Claudeの状態は、その下の`providers\claude`に分けて保存します。残量キャッシュにはsalt・HMAC識別値・上限付き履歴と、アプリ更新後に旧版の取得停止状態を再試行するための取得方式の版番号も保存し、アカウントの変更時には履歴を区切ります。これは仮名化であり、暗号化や完全な匿名性を保証するものではありません。通知領域のシンボルはインストール済み公式拡張機能から読み、不透明度18%で表示します。画像の送信・同梱はせず、見つからなければ数字とゲージだけを表示します。

Windows版とMac版は、起動の約15秒後とその後24時間ごと、またウィンドウを開いたときに前回の確認から10分以上経過していれば、`https://api.github.com/repos/zeusu-sato/codex-usage-tray/releases`へ匿名のGETを送り、新しい版を確認します。認証情報・Cookie・メールアドレス・残量・識別子は送らず、User-Agentは`CodexUsageTray`だけです。通常の通信と同様に、GitHubにはIPアドレスが届き、GitHubの方針に従って扱われます。新しい版があれば、メニューとウィンドウに **v… にアップデート** を表示します。Windows版は押したときだけ、インストーラとリリースの`SHA256SUMS.txt`をGitHubからダウンロードし、SHA256が一致した場合だけ実行します。Mac版は押したときだけ、CPUに合うZIPとリリースの`SHA256SUMS.txt`をGitHubからダウンロードし、SHA256とアプリの識別子・バージョンが一致した場合だけ置き換えて再起動します。失敗した場合は元のアプリに戻し、ブラウザーで配布ページを開きます。自動では更新しません。Linux版はこの確認を行いません。

**はい** を明示的に押したときだけ、表示されるCodexコンソールでAIレビューを始めます。**いいえ・Escape・×では開始しません**。AIレビューのプロンプトや調査対象は既存のCodex設定に従って処理され、Usageを消費します。通常の監視とは異なり、AIレビューでは公式情報のオンライン調査を行う場合があります。報告書を開く操作や、作成済み候補の有効・無効切り替えだけで、新しいAIレビューは始まりません。

**ClaudeのAIレビューにもCodexを使い、はいを選んだ場合だけCodexのUsageを消費します。** 確認画面でその区別を示し、従来と同じ最上位モデル・最大推論強度の選択手順を使います。選択が曖昧なら推論前に確認します。通常のClaude監視にAIレビューは必要ありません。

追加対策を有効にするとグローバルなCodexの`AGENTS.md`へ管理対象ブロックを追加し、ログイン時起動を有効にするとユーザーのStartupに専用ショートカットを作成します。削除前に両方を無効にしてアプリを終了してください。インストーラ版を **設定** → **アプリ** からアンインストールすると、アプリが作ったショートカットも削除しますが、保存先は残ります。報告書・バックアップは、不要と判断した後に保存先から別途削除できます。公開Issueに保存先全体や認証ファイル、個人の指示、AIの会話全体を添付しないでください。

Claudeの候補を別途有効にした場合は、`%USERPROFILE%\.claude`（または`CLAUDE_CONFIG_DIR`）の`CLAUDE.md`が対象です。製品ごとのスイッチは独立しています。CLAUDEのバックアップにも元の私的な指示が含まれます。

Mac版の保存先は`~/Library/Application Support/CodexUsageTray`です。ClaudeとAntigravityの状態は、同じ構造の`providers/claude`と`providers/antigravity`へ分離します。ログイン時起動はMacのログイン項目登録を使います。「はい」の後だけ、承認済みのAIレビュー用フォルダーへ引数を安全に引用した`.command`を作り、Terminalで対話形式のAIレビューを開きます。アプリはKeychainの内容を読み取り・コピーしません。削除前に追加対策とログイン時起動をOFFにしてください。

## Credit mode

Credit mode uses only fields in existing replies: Codex `credits.hasCredits`, `credits.unlimited`, `credits.balance`, `rateLimitReachedType`, and `spendControlReached` from the selected Codex bucket; Claude `rate_limits.extra_usage.is_enabled`, `monthly_limit`, `used_credits`, and `currency`. No new API, method, or token read is added. Claude amounts are in currency minor units; USD is displayed as the remaining amount up to this month’s limit, not an account balance. A null monthly limit means unlimited; invalid or missing limits are unknown. Non-USD amounts are not displayed. Credit mode is shown only after Usage exhaustion and does not produce a usage forecast. The quota cache writes schema 2 and still reads schema 1 without credit data or discarding history.

Creditモードでは既存の応答から上記のフィールドだけを追加で取り出します。新しいAPI・メソッド・トークンの読み出しは使いません。Claudeの金額は残高ではなく、今月の上限までの残りです。金額情報は既存の残量キャッシュに保存します。
