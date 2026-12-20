# v0.6.12 — Antigravity の不足見込みの修正

- Antigravity の不足見込みが、一時的な増減で誤って赤になることがあった問題を修正しました。

English:

- Fixed an issue where temporary changes in Antigravity usage could incorrectly show a red shortage forecast.

# v0.6.11 — Antigravity の灰色アイコンの修正

- Antigravity のアイコンが灰色のまま続く問題を修正しました。Ultra プランなどで残量が補充されたり、リセット時刻が揺れたりすると、残量の推移の記録が消えていました。前回と今回のリセット時刻がどちらも 120 秒以上先なら同じ期間として記録を引き継ぎ、同じ期間の中で残量が増えたときは過去の記録に増加分を足します。
- 取得が止まったときの失敗の記録に、/usage 画面のどの部分が見えていたかを残すようにしました。画面の文字やメールアドレスは保存しません。

English:

- Fixed an issue where the Antigravity icon could stay gray. When usage was refilled (for example on the Ultra plan) or the reset time drifted, the usage history was discarded. If both the previous and current reset times are at least 120 seconds away, they are now treated as the same period and the history carries over. If the remaining amount rises within the same period, the increase is added to past samples.
- When a read stalls, the failure record now notes which parts of the /usage screen were visible. Screen text and email addresses are not saved.

# v0.6.10 — Antigravity の残量取得の修正

- Antigravity のアイコンが灰色のままになることがある問題を修正しました。agy の更新後も、同じアカウントの残量の推移を引き継ぎます。
- Claude と GPT の枠が表示されていなくても、Gemini の残量がそろっていれば取得できるようにしました。

English:

- Fixed an issue where the Antigravity icon could remain gray. Usage history for the same account now carries over after an agy update.
- Usage reads now succeed when the Gemini limits are complete, even if the Claude and GPT limits are not displayed.

# v0.6.9 — Antigravity の起動し直し

- Antigravity の残量取得で、agy の起動直後に画面が約 15 秒止まった場合、agy を終了して 1 回だけ起動し直します。締切の 50 秒の範囲内で行います。
- 取得が時間切れになったときの記録を増加しました。止まった画面の種類を示す目印、受信量、最後の受信からの秒数、PC のアイドル秒数と画面ロックの有無、起動し直しの有無、agy のバージョン、agy 自身のログに起動完了などが表示されたかどうかです。画面ロックの有無は Windows のみで、Mac はアイドル秒数のみです。数値と真偽値だけを保存し、画面の文字、ログの文字列、メールアドレスは保存しません。外部へは送りません。
- agy が初期設定前の配色選択画面を表示しているとき、「初期設定が済んでいません」と正しく表示されるよう修正しました。

English:

- When reading Antigravity usage, if the screen stalls for about 15 seconds right after agy starts, agy is now closed and started again once. This happens within the 50-second deadline.
- The record for a timed-out read now includes more detail: a marker for the kind of screen it stalled on, the amount received, seconds since the last data arrived, PC idle seconds and whether the screen is locked, whether a restart happened, the agy version, and whether agy's own log showed startup completing. Screen lock status is Windows only; Mac records idle seconds only. Only numbers and true/false values are saved. Screen text, log text and email addresses are not stored, and nothing is sent externally.
- Fixed the message when agy shows its color theme selection before initial setup: it now correctly reports that setup is not finished.

# v0.6.8 — Antigravity の時間切れの記録

- Antigravity の残量の読み取りが時間切れになったとき、停止した段階、その段階の経過秒、画面が最後に変化してからの秒、表示されたグループ数と枠数を失敗の記録に残すようにしました。画面の文字やメールアドレスは保存しません。
- Antigravity の読み取りの締切を 30 秒から 50 秒に延ばし、Windows と Mac のトレイが待つ時間を 90 秒にしました。Codex と Claude は 60 秒のままです。失敗時の 45 秒後の再試行は従来どおりです。

English:

- When reading Antigravity usage times out, the failure record now includes the stage where it stopped, seconds spent in that stage, seconds since the screen last changed, and the number of groups and limits seen. Screen text and email addresses are not saved.
- The Antigravity read deadline is extended from 30 to 50 seconds, and the Windows and Mac tray now wait up to 90 seconds for it. Codex and Claude stay at 60 seconds. The single retry after 45 seconds on failure is unchanged.

# v0.6.7 — Antigravity の取得失敗への対策

- Antigravity の読み取りに時間がかかったとき、記録が残らないまま「?」が表示されることがある問題を修正しました。トレイが残量の確認を待つ時間を 60 秒に延ばしました。従来は Windows が 30 秒、Mac が 35 秒でした。
- Antigravity の読み取りは、確認の開始からおよそ 30 秒で完了するようにしました。時間切れになった場合も、トレイが待つのをやめる前に記録されます。
- 確認を始めた時刻を agy の起動前に保存し、想定外のエラーはエラーの種類だけを記録するようにしました。画面の文字、エラーメッセージ、アカウントの情報は保存しません。
- 読み取りに失敗したときは、5 分後を待たずに 45 秒後に一度だけ再試行します。再試行が完了するまでは前回の値を表示します。

English:

- Antigravity: fixed an issue where a slow read could leave the tray showing "?" with no record of what happened. The tray now waits up to 60 seconds for a usage check, up from 30 seconds on Windows and 35 seconds on Mac.
- Antigravity: the read now finishes within about 30 seconds of the check starting, so a timeout is recorded before the tray stops waiting.
- Antigravity: the start time of each check is saved before agy is launched, and unexpected errors are recorded by error type only. Screen text, error messages and account details are not stored.
- Antigravity: after a failed read, the tray retries once 45 seconds later instead of waiting 5 minutes, and keeps showing the previous value until the retry finishes.

# v0.6.6

残量のリセット直後に「?」が表示される問題を修正しました。

# v0.6.5 — Mac 版のワンクリック更新

- Mac 版で **v… にアップデート** を押すと、Windows 版と同様に、新しい版の ZIP と `SHA256SUMS.txt` を GitHub からダウンロードし、SHA256 とアプリの識別子・バージョンを確認してから、アプリを置き換えて再起動します。これまでは配布ページを開くだけでした。
- ダウンロード先は GitHub だけです。照合や置き換えに失敗した場合は元のアプリに戻し、配布ページを開きます。自動では更新しません。
- この機能は v0.6.5 から入るため、実際に使えるのは次の版への更新からです。

# v0.6.4 — Mac 版の Antigravity 修正

- Mac 版で Antigravity の残量を取得できなかった問題を修正しました。

# v0.6.3 — Mac 版の更新通知

- Mac 版でも、新しいバージョンがあればウィンドウとメニューにお知らせを表示するようにしました。

# v0.6.2 — Antigravity の残量取得を改善

- Antigravity の残量がときどき「?」になる問題への対策と、原因を調べるための記録を追加しました。

# v0.6.1 — Antigravity の取得と表示の修正

- agy の起動直後にお知らせが表示されると、「初期設定が済んでいません」として取得に失敗していた問題を修正しました。「esc to dismiss」と書かれたお知らせは、Esc を押して閉じてから /usage を入力します。Esc は最大3回までです。お知らせの文面は判定に使いません。フォルダー信頼の確認・初回設定・ログイン画面では、従来どおり何も入力せずに終了します。
- 初期設定が済んでいないとき、Antigravity タブの見出しに「初期設定が済んでいません」と表示します。対処は見出しのツールチップに表示します。
- 大きな数字と一覧の残量を、Codex・Claude と同じ整数で表示します。小数は切り捨てるため、94.24% は 94% と表示します。
- Antigravity IDE がインストールされている場合、そのロゴをトレイアイコンの背景に表示します。ロゴの画像はアプリに含めず、インストール済みの Antigravity IDE から読み込みます。見つからなければ、従来どおり数字とゲージだけを表示します。Mac での表示は未確認です。

# v0.6.0 — Antigravity の残量表示

- Google Antigravity の残量を、3つ目のトレイアイコンと「Antigravity」タブに表示します。大きな数字は Gemini の週間枠と5時間枠のうち少ないほうです。一覧には Gemini と Claude/GPT の各2枠を表示します。
- 公式の Antigravity CLI である agy のインストールとログインが必要です。agy には残量を返す公開の仕組みがないため、見えない疑似端末で agy を起動し、/usage と入力して表示された画面の文字を読み取ります。非公式な読み方のため、agy の更新で画面が変わると読めなくなることがあります。そのときは未確認と表示し、推測した値は出しません。
- agy へ送るキーは /usage・Enter・Esc・Ctrl+C と、端末として必要なカーソル位置の応答だけです。Enter は、入力欄が /usage だけになり、コマンド候補の先頭に usage が出たときだけ押します。ログイン画面・初回設定・フォルダー信頼の確認が表示されたときは何も入力せずに終了します。プロンプトは送らず、Usage を消費しません。30秒で強制終了します。
- agy は `providers/antigravity/agy-workspace` フォルダーで起動します。信頼の確認で止まると「初期設定が済んでいません」と表示されます。そのフォルダーで agy を一度起動して信頼してください。
- 画面のメールアドレスは保存もログ出力もしません。アカウントの区別には、ローカルの salt を使った HMAC-SHA256 の識別値だけを保存します。agy の認証情報や設定ファイルは読みません。アプリ自身の外部通信は増えていません。agy 自身の通信と記録は agy の設定に従います。
- Antigravity タブには、追加対策・AIレビュー・バージョン監視はありません。
- リセット時刻は、agy が表示する残り時間から換算した目安です。1分程度ずれることがあります。
- 取得間隔は、ほかの製品と同じ5分です。
- Linux 試作版は Antigravity に対応していません。

# v0.5.12 — 残量表示を整理

- Windows と Mac の通常時に重複していた残量の見出しを削除しました。

# v0.5.11 — Claude の残量取得を修正

- Claude Code が system 行を返したときに残量を取得できない問題を修正しました。利用枠以外の未知の行も破棄し、利用枠の応答は引き続き検証します。

# v0.5.10 — Claude Code 2.1.330 対応

- Claude Code 2.1.330 が返しうる応答の形式に合わせ、Claude の残量取得の互換性を広げました。
- Fable などモデル別の週間枠を、一覧に残量とリセット時刻だけ表示します。主な数字は従来どおり全体の週間枠です。
- 追加利用の使用額が月間上限を超えても、残りをマイナス表示しません。
- 取得に失敗したときの理由を、端末内の記録で細かく区別します。残量や生の応答は保存しません。

# v0.5.9 — 更新と見直しの修正

- Windowsの更新エラーが文字化けしていた問題を修正しました。
- 更新のダウンロード先をGitHubの配布元に限定しました。
- AIレビューの依頼文から、ユーザー名を含むパスを除きました。

# v0.5.8 — Credit 表示の修正

- Credit 残高の小数を省き、重複する表示を整理しました。

# v0.5.7 — アンインストールの修正

- 日本語や空白を含むインストール先でも、アンインストール時にスタートアップのショートカットを削除します。

# v0.5.6 — 更新エラーの改善

- Windowsの更新エラーを状況に応じて表示し、再試行できるようにしました。
- 更新時の一時ファイルを削除します。

# v0.5.5 — 更新確認

- Windowsでウィンドウを開いたときにも新しい版を確認します。前回の確認から10分以内は問い合わせません。
- 予測の表示を短い名詞に揃え、Credit利用中は予測を表示しません。
- Macの取得失敗時の表示をWindowsに合わせました。

# v0.5.4 — Shorter failure display

UI release for Windows x64 and macOS 13+ (Apple Silicon / Intel). [Windows and Mac downloads](https://github.com/zeusu-sato/codex-usage-tray/releases/tag/v0.5.4). Early beta with a Japanese UI.

- When the current quota cannot be read, the window shows only the heading **Usage 未確認**, the last retrieved quota, and the time it was retrieved. The reason and the five-minute recheck are a tooltip on the heading and the quota lines. This applies to Codex and Claude Code on Windows and Mac.
- When Claude Code returns no usage limits, the tooltip says that Claude Code could not get the quota from Claude's servers and that this may be a temporary problem on Claude's side. The failures seen on November 15 were of this kind: Claude Code itself could not retrieve its usage. They were not caused by how the app reads the quota or by the v0.5.3 changes.
- No new API, method, or token read is added.

**残量を確認できないときの表示を短くしました。** 画面には見出し「Usage 未確認」と、前回取得した残量、取得時刻だけを表示します。理由と5分ごとの再確認は、見出しと残量の行のツールチップに移しました。WindowsとMac、CodexとClaude Codeの両方が対象です。

Claude Codeが利用枠を返さなかったときは、Claude CodeがClaudeのサーバーから利用枠を取得できず、Claude側の一時的な問題の可能性があることをツールチップで案内します。11月15日に起きた取得の失敗はこの種類で、Claude Code自身が利用状況を取得できなかったものです。アプリの取得方法やv0.5.3の変更が原因ではありません。新しいAPI・メソッド・トークンの読み出しはありません。

---

# v0.5.3 — Shorter window text

UI release for Windows x64 and macOS 13+ (Apple Silicon / Intel). [Windows and Mac downloads](https://github.com/zeusu-sato/codex-usage-tray/releases/tag/v0.5.3). Early beta with a Japanese UI.

- The quota scope note ("対象: …") moved from the window to a tooltip on the quota line.
- The forecast shows one short line; the basis of the estimate is a tooltip on that line.
- The version-change notice appears in the window only when a stopped add-on policy needs attention, as a heading and the current version. Otherwise it stays in the tooltip of the 追加対策 heading. A failed check still shows its message.

**ウィンドウの文言を短くしました。** 「対象: …」の説明は、残量の行のツールチップに移しました。予測は短い1行だけを表示し、概算の根拠は、その行のツールチップに移しました。

クライアントの版が変わったときの表示は、停止した追加対策があるときだけ、見出しと現在の版の2行を画面に出します。追加対策がないときは、「追加対策」の見出しのツールチップに留めます。確認に失敗したときは、従来どおり画面に表示します。

---

# v0.5.2 — Windows installer and update check

Feature release for Windows x64 and macOS 13+ (Apple Silicon / Intel). [Windows and Mac downloads](https://github.com/zeusu-sato/codex-usage-tray/releases/tag/v0.5.2). Early beta with a Japanese UI.

- Adds a Windows installer, `CodexUsageTray-Setup-0.5.2.exe`. It is unsigned, needs no administrator rights, and installs to `%LOCALAPPDATA%\Programs\CodexUsageTray`. Uninstalling it also removes the login-startup shortcut the app manages; data in `%LOCALAPPDATA%\CodexUsageTray` remains. The ZIP is still available.
- The Windows app checks for new versions about 15 seconds after start and every 24 hours, with an anonymous request to the public GitHub release list. When a newer version exists, the menu and window show **v… にアップデート**. Only when you click it does the app download the installer, verify its SHA256, and run it. The Mac and Linux apps do not check. See [Privacy](PRIVACY.md).
- Windows login startup is now matched by the full executable path. If a `CodexUsageTray.exe` in another location is registered, the item shows as off; the app does not rewrite the entry automatically.
- The window title shows the app version.
- Tidies the UI wording: 見通し is now 予測, 判定待ち is now 予測準備中, the review actions are **AIレビュー…** and **AIレビューの結果**, and the confirmation buttons are **はい** and **いいえ**. Explanations that were always shown, such as the tray-icon hint and the check intervals, are now tooltips.
- Fixes garbled Japanese text in the v0.5.1 release notes.

Installing, installing over an existing version, and uninstalling were checked in CI. Updating from v0.5.1 or earlier requires running the installer once by hand, because those versions have no update check. Mac checks on real hardware remain those from November 1: v0.5.1 retrieved Codex and Claude weekly quota using real accounts on an M1 Mac; Codex matched `/status`, while Claude has not yet been compared with claude.ai. Keychain behavior remains unverified, and Mac packages are still ad-hoc signed only and not notarized.

**Windows版にインストーラを追加し、新しい版を確認できるようにしました。** `CodexUsageTray-Setup-0.5.2.exe`は未署名で、管理者権限は不要です。`%LOCALAPPDATA%\Programs\CodexUsageTray`にインストールします。アンインストールすると、アプリが管理するログイン時起動のショートカットも削除しますが、`%LOCALAPPDATA%\CodexUsageTray`のデータは残ります。ZIP版も引き続き配布します。

Windows版は、起動の約15秒後と、その後24時間ごとに、GitHubの公開リリース一覧へ匿名で問い合わせます。新しい版があれば、メニューとウィンドウに **v… にアップデート** を表示します。押したときだけインストーラをダウンロードし、SHA256を照合してから実行します。Mac版とLinux版はこの確認を行いません。

ログイン時起動は、実行ファイルのフルパスで判定するようにしました。別の場所の`CodexUsageTray.exe`が登録されている場合はオフと表示し、登録は自動では書き換えません。ウィンドウのタイトルには版番号を表示します。

UIの文言を整理しました。「見通し」は「予測」、「判定待ち」は「予測準備中」、「AIで見直す…」は「AIレビュー…」、「見直し結果を開く」は「AIレビューの結果」になり、確認のボタンは「はい」「いいえ」です。通知領域のアイコンの表示方法や確認の間隔など、常に表示していた説明はツールチップに移しました。v0.5.1のリリースノートの日本語の文字化けも修正しています。

インストール、上書きインストール、アンインストールはCIで確認しました。v0.5.1以前には新しい版の確認がないため、v0.5.1以前から更新するときは、インストーラを一度手動で実行してください。Macの実機確認は11月1日の範囲のままです。M1 Macの実アカウントでv0.5.1がCodexとClaudeの週間枠の残量を取得し、Codexは`/status`の値と一致しました。Claudeの値とclaude.aiの一致、Keychainの動作は未確認です。Mac版はアドホック署名のみで、Apple公証は行いません。

---

# v0.5.1 — Claude plans without a five-hour limit

Fix release for Windows x64 and macOS 13+ (Apple Silicon / Intel). [Windows and Mac downloads](https://github.com/zeusu-sato/codex-usage-tray/releases/tag/v0.5.1). Early beta with a Japanese UI.

- Shows Claude quota from the weekly window alone when the reply has no five-hour window or reports it as `null`. Plans such as Ultra (formerly Max 20x) no longer have the five-hour limit, which turned the Claude tray icon into `?`. The weekly window is still required; a reply without it remains unknown.
- When Claude temporarily returns no usage limits, the app now says the quota could not be retrieved for now and will be checked again in five minutes, instead of reporting an unsupported reply format. The failure reason is recorded separately so temporary failures and incompatible replies can be told apart.
- No new API, method, or token read is added.

Both changes were checked with synthetic replies in automated tests. On November 1, v0.5.1 retrieved Codex and Claude weekly quota using real accounts on an M1 Mac; Codex matched `/status`, while Claude has not yet been compared with claude.ai. Keychain behavior remains unverified, and Mac packages are still ad-hoc signed only and not notarized.

**5時間枠がないClaudeのプランでも、週間枠だけで残量を表示します。** Ultra（旧Max 20x）などで5時間枠がなくなり、Claudeの表示が「?」になっていました。応答に5時間枠がない、または空のときは週間枠だけを使います。週間枠がない応答は引き続き未確認にします。

Claudeが利用枠を一時的に返さなかったとき、「応答が対応形式と一致しません」ではなく「一時的に取得できませんでした」と案内し、5分ごとに再確認します。新しいAPI・メソッド・トークンの読み出しはありません。

自動テストは架空データで確認しています。WindowsとMac両CPUの配布版に反映しています。MacはmacOS 13以降が対象です。11月1日にM1 Macの実アカウントでCodexとClaudeの週間枠の残量を取得し、Codexは`/status`の値と一致しました。Claudeの値とclaude.aiの一致は未確認です。Keychainの動作は未確認で、Mac版はアドホック署名のみ、Apple公証は行いません。

---

# v0.5.0 — Credit mode and client update tracking

Feature release for Windows x64 and macOS 13+ (Apple Silicon / Intel). [Windows and Mac downloads](https://github.com/zeusu-sato/codex-usage-tray/releases/tag/v0.5.0). Early beta with a Japanese UI.

- Adds Credit mode. When Usage is exhausted but credits let you continue, the tray number turns purple. Codex shows its credit balance in at most three characters (for example `61k`), with the exact balance in the tooltip. Claude, when extra usage is on, shows the amount left up to this month's spending limit. **This is not an account balance.** `∞` means no limit and `¤` means an unknown amount. No forecast is made in this mode. The experimental Linux tray shows the same.
- Credit mode reads a few more fields from the existing replies: Codex credit and limit-reached fields, and Claude's extra-usage switch, monthly limit, used amount, and currency. No new API, method, or token read is added. See [Privacy](PRIVACY.md#credit-mode).
- Follows a registered client update instead of stopping quota reads, when the update replaces the extension folder or the selected installation disappears. The version check still reports the change.
- Obsolete editor extension binaries left on `PATH` no longer hide a standalone CLI further along `PATH`.
- Records a successful Windows quota read with Claude Code 2.1.291 and adds test coverage for newer client versions. See [protocol evidence](CLAUDE_METADATA_PROTOCOL.md).
- UI tests no longer leave stale tray entries in the Windows taskbar settings. Large source files were split without behavior changes.

Codex Credit mode was checked with a real account. Claude extra-usage display was checked only with synthetic data; a real Claude account in that state has not been tested. Mac real-account/Keychain behavior remains unverified, and Mac packages are still ad-hoc signed only.

**Usageを使い切ったあともCreditで使い続けられるとき、トレイにCreditを紫の数字で表示します。** CodexはCreditの残高を最大3文字（例：`61k`）で表示し、ツールチップに正確な残高を出します。Claudeは追加利用がオンのとき、今月の上限までの残りを表示します。**Claudeの金額は本当の残高ではありません。** `∞`は上限なし、`¤`は金額不明です。このモードでは予測をしません。Linux試作版も同じ表示です。

Credit表示のため、既存の応答から読み取る項目が増えました（CodexのCredit関連、Claudeの追加利用の有効・今月の上限・使用額・通貨）。新しいAPI・メソッド・トークンの読み出しはありません。詳しくは[プライバシー](PRIVACY.md#credit-mode)をご覧ください。

クライアントを更新して登録中の拡張機能が入れ替わっても、残量取得を止めずに追従します。`PATH`に古いエディター拡張の実行ファイルが残っていても、単体CLIを見つけます。WindowsのClaude 2.1.291で残量取得を確認しました。UIテストがタスクバー設定に古いトレイ項目を残さないようにし、大きいファイルを動きを変えずに分割しています。

実アカウントで確かめたのはCodexのCredit表示だけです。Claudeの追加利用の表示は架空データでのみ確認しています。Macの実アカウント／Keychainでの確認とApple公証は未実施です。

---

# v0.4.1 — Claude metadata compatibility

Compatibility fix for Windows x64 and macOS 13+ (Apple Silicon / Intel). [Windows and Mac downloads](https://github.com/zeusu-sato/codex-usage-tray/releases/tag/v0.4.1). Early beta with a Japanese UI.

- Removes the exact Claude 2.1.263 quota pin. Identified stable versions 2.1.263 or newer may attempt the same bounded metadata exchange, with no fixed upper version. Every response must pass the supported schema; incompatible responses remain unknown.
- A client update still retires old additional instructions, but a version mismatch alone does not stop quota reads. No AI review or instruction reactivation is required for compatible quota monitoring.
- Retains the literal safe startup flags, only `initialize` and `get_usage` controls, skipped transcript analysis, output/time limits, process cleanup, and account sanitization. Unexpected behavioral analysis data is rejected. No prompts, weaker-model fallback, or AI quota-recovery path are added.
- Drops inherited VS Code integration hints from the metadata child and retries a previously version-blocked cache once after the transport revision changes, while retaining normal refresh throttling.
- Adds a [Mac manual checklist](../macos/MANUAL_CHECKS.ja.md). Official Windows 2.1.263 and 2.1.266 control paths were statically inspected; see [evidence and limits](CLAUDE_METADATA_PROTOCOL.md). This internal interface has no stable public API guarantee. Future responses and Mac real-account behavior still need validation.

**Claude更新後も、互換性のある残量取得を続ける修正です。** 2.1.263限定を外し、2.1.263以降の安定版で取得を試します。上限の版は固定せず、毎回の応答を検証し、非互換なら未確認にします。旧対策の停止は維持しますが、それだけを理由に残量取得は止めません。AI見直しや旧対策の再有効化は不要です。

通常監視は引き続き固定の制御2通だけで、プロンプトやAIによる代替取得はありません。公式Windows版2.1.263・2.1.266の静的確認に加え、Windowsの2.1.266で実際の残量取得を確認しています。将来版の互換性やMac実アカウントでの動作保証とは別です。配布物のCI検証は架空データを使い、実アカウントでのAIレビューは検証していません。

---

# v0.4.0 — native macOS menu-bar app

[Windows and Mac downloads](https://github.com/zeusu-sato/codex-usage-tray/releases/tag/v0.4.0). Early beta; Japanese UI and JST quota labels.

- Adds an AppKit menu-bar application for macOS 13+, with separate Apple Silicon and Intel packages. Each `.app` includes its Python backend.
- Two provider icons, native switches, a shared window, client selection, and optional macOS login startup preserve the Windows workflow. Routine checks use metadata and local arithmetic without AI inference.
- A fresh Yes opens the existing interactive Codex review in Terminal, retaining best-available model selection and maximum supported reasoning. Existing review and proposal safeguards remain in place.
- Adds macOS extension/native CLI discovery, Application Support storage, process-group cleanup, and PID start-time checks. Windows behavior retains its existing tests.
- Mac packages are ad-hoc signed, not Developer ID signed or notarized. See [Mac setup and validation scope](../macos/README.md). Claude remains experimental and limited to 2.1.263; Mac real-account/Keychain behavior is unverified.

**Macのメニューバー版を追加しました。** Apple Silicon／Intel向けのアプリにPython実行環境を同梱し、2つの残量アイコン・色の目安・対策スイッチ・バージョン確認・任意のログイン時起動をまとめています。AI見直しは「はい」の後だけTerminalで開き、品質・モデル選択・推論強度の条件を維持します。

macOS 13以降向けの初期ベータです。Developer ID署名・Apple公証、Mac実アカウントでの取得確認は未実施です。Claudeの試験対応は2.1.263限定です。

---

# v0.3.0 — Codex + Claude tray monitoring

[Windows x64 download and source](https://github.com/zeusu-sato/codex-usage-tray/releases/tag/v0.3.0). Early beta with a Japanese interface. The sections below preserve earlier release history.

- Adds separate Codex and Claude tray icons with one shared tabbed window and provider-specific state. Local official extension symbols appear at 18% opacity; without an available image, only the number and gauge appear. Images are not bundled.
- Adds experimental Claude metadata reads for **exactly 2.1.263**, using only initialization and `get_usage` controls. Other versions stop before the metadata session starts. Only the global five-hour and weekly windows are included; partial or unsupported responses cannot report current allowance. Model-specific limits and extra usage remain outside the display.
- Preserves known amounts when reset time is absent, without inventing a reset or a forecast for that window. Local salted HMAC account scope separates history without saving raw account metadata; missing identity prevents forecasting. Small reset-time jitter keeps same-cycle history away from reset boundaries, without changing the displayed reset time.
- Routine checks and forecasts use no AI inference. Claude review runs through Codex only after **Yes** and consumes Codex allowance, using the existing best-available-model / maximum-supported-reasoning selection flow. Enabling a reviewed Claude proposal separately targets `CLAUDE.md`; Codex retains `AGENTS.md`.

The Claude control interface is internal and experimental. Local implementation and fixture checks do not establish support for other versions, accounts, or future service behavior. Existing review safeguards and the lack of a general Usage-saving guarantee still apply.

## 日本語

**v0.3.0のWindows x64版とソースを公開しました。** 日本語UIの初期ベータ版です。下記には旧リリースの履歴も残しています。

- Codex・Claudeの2個の通知領域アイコンと、共通タブ画面を追加します。状態は製品別に保存します。インストール済み公式拡張機能のシンボルを不透明度18%で使い、画像がなければ数字とゲージのみ表示します。画像は同梱しません。
- Claudeの内部メタデータ取得は**2.1.263限定**です。他版では取得用起動前に停止し、全体の5時間枠・週間枠が揃わない応答も未確認扱いにします。モデル別制限・追加利用分は対象外です。
- リセット時刻がない枠も既知の残量は表示しますが、その枠の予測はしません。ローカルsaltによるHMACで履歴の連続性を区別し、アカウント情報の原文は保存しません。識別できない場合は予測を保留します。
- 通常監視・概算のAI推論はありません。ClaudeのAI見直しも、**はい**を選んだ場合だけCodexで行い、CodexのUsageを消費します。モデル・推論強度の選択と確認は従来と同じです。候補を別途ONにしたときの適用先はClaudeが`CLAUDE.md`、Codexが`AGENTS.md`です。

内部APIの実験的な対応であり、他のバージョンやアカウント、将来のサービス変更への対応を保証しません。Usage削減を一般的に保証するものでもありません。

---

# v0.2.0 — spending outlook and switch repaint fix

[Windows x64 download and source](https://github.com/zeusu-sato/codex-usage-tray/releases/tag/v0.2.0). This remains an early beta with a Japanese interface.

- Tray and headline colors now estimate whether the recent spending pace will last until reset: green for margin, yellow for caution, red for likely shortage. The number remains the actual reported percentage. A separate outlook label explains the estimate.
- Gray numbers distinguish an unready forecast from unknown quota (`?`). Weekly forecasts need about one hour of observations; five-hour windows need about 30 minutes. Multiple windows use the least favorable outlook.
- Bounded local arithmetic reuses existing five-minute readings, with at most 24 hours / 289 timestamp-percentage pairs per window. It adds no AI inference, network requests, polling, or continuous analysis process. Reset changes, refills, clock reversals, and client changes restart the relevant history.
- Reporting precision and a margin are accounted for. This is a rough projection including idle time; changed work patterns can change the outcome.
- The ON/OFF switch now paints an opaque background every time, preventing old text from showing behind it after a layout or status update.

The existing no-AI monitoring, optional review consent, and optional policy controls are unchanged. See [Privacy](PRIVACY.md) for local history storage and [README](../README.md) for the calculation and limits.

## 日本語

残量の数字はそのままに、最近の消費ペースで次のリセットまで持つかを色で表示します。緑は余裕あり、黄はペースに注意、赤は不足しそう、灰色の数字は判定待ち・見通し未確認です。残量自体が未確認の場合は引き続き`?`を表示します。

Weeklyでは約1時間、5時間枠では約30分の履歴から判定を始めます。既存の5分ごとの取得データだけを使う軽い計算で、AIも通信も取得頻度も増えません。リセットや残量補充などで履歴を区切ります。今後の使い方が変われば見通しも変わる目安です。

ON/OFFトグルの背景を毎回塗り直し、更新前の文字が裏に透けて見える不具合も修正しました。

---

# v0.1.0 — initial beta

Unofficial Codex Usage Tray for **Windows x64**, with a **Japanese interface**. [Download the ZIP or browse the source](https://github.com/zeusu-sato/codex-usage-tray/releases/tag/v0.1.0).

## Included

- Remaining Codex allowance as a tray number and gauge, with reset information on hover and per-window detail in the main window.
- Metadata-only quota checks at startup and every 5 minutes; local client checks every 15 minutes; manual refresh.
- Explicit selection when multiple supported Codex installations are found.
- Change notifications and an optional AI review, started only after **Yes**. Current official model metadata determines the best available model and maximum supported reasoning effort when unambiguous; otherwise the visible console asks before inference. It uses Standard speed, existing approval controls, and a `workspace-write` sandbox scoped to the review folder.
- A readable review report and optional additional instructions. First run uses native Codex behavior with no added policy. Only a separate ON action applies a reviewed proposal to an app-owned, guarded global AGENTS block.
- Single instance per data directory, hidden `--tray` startup, and opt-in Windows login startup.
- A ZIP containing the native Windows Forms UI and a PyInstaller one-directory backend. End users do not need a separate Python installation. Existing Codex and its login are required.

## Limits of this release

- Initial observation is labeled as a monitoring reference, not a verified workaround. There is no universal Usage-saving claim or established causal claim about subagent behavior.
- Quota is a delayed server snapshot, not a live token meter. Unknown/stale data uses `?`; reset times do not create assumed 100% readings. The headline reflects the lowest reported Codex window, without combining unrelated pools.
- The UI and confirmation dialogs are Japanese. Date/time labels currently use JST (UTC+9).
- Windows controls tray icon visibility. Drag the icon out of **^** to keep it visible.
- Additional instructions affect global Codex guidance only after the user enables a proposal. Changed or unverifiable clients stop an old policy from applying. There is no calendar expiry or automatic baseline approval.
- No app self-update, automatic AI retries, weaker-model fallback, or recurring online research. The explicitly requested AI review can use online research and consumes Codex allowance.
- Account/client/API combinations that cannot provide the supported metadata remain unknown. Codex is not bundled.

See [Privacy](PRIVACY.md) for local files, AI consent, and removal. Application code is MIT licensed; bundled dependencies retain their own licenses. This is an independent project, not an OpenAI release.

## 日本語

**Windows x64・日本語UIの初期ベータ版**です。通知領域にCodexの残量とゲージを表示し、5分ごとの残量取得、15分ごとのローカルなバージョン確認、手動更新に対応します。Pythonの別途インストールは不要です。Codex本体のインストールとログインは必要です。

通常の監視ではAIを使いません。変更通知または手動操作から **はい** を選んだときだけ、利用可能な最上位モデル・最大推論強度での見直しを依頼します。公式カタログだけでは選べない場合は、推論前にコンソールで選択を求めます。**いいえ・Escape・×ではAIを開始しません**。

初回は追加対策なしでCodexの通常動作を使います。見直し結果を読み、必要な候補をユーザーが有効にした場合だけ、グローバルAGENTSへ条件付き指示を追加します。初回の監視基準を「対策済み」とは扱わず、Usage削減も保証しません。

残量には反映遅れがあり、未確認時は`?`を表示します。時刻はJSTです。常時表示には **^** 内からアイコンをドラッグしてください。ログイン時起動は任意で、アプリの更新は手動です。
