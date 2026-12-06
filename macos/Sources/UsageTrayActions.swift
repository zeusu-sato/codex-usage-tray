import AppKit
import ServiceManagement
import CryptoKit

extension UsageController {
    func showWindow() { showRequested = true; NSApp.activate(ignoringOtherApps: true); window?.makeKeyAndOrderFront(nil) }
    @objc func trayClicked(_ sender: NSStatusBarButton) {
        selected = sender.tag; render()
        if NSApp.currentEvent?.type == .rightMouseUp {
            let menu = NSMenu()
            let open = menu.addItem(withTitle: states[selected].name + "の残量を開く", action: #selector(openFromMenu), keyEquivalent: ""); open.target = self
            let update = menu.addItem(withTitle: "更新", action: #selector(refreshClicked), keyEquivalent: ""); update.target = self
            if let version = updateVersion { let item = menu.addItem(withTitle: updateInstalling ? "ダウンロード中…" : "v\(version) にアップデート", action: #selector(openUpdate), keyEquivalent: ""); item.target = self; item.isEnabled = !updateInstalling }
            menu.addItem(.separator()); let exit = menu.addItem(withTitle: "終了", action: #selector(quit), keyEquivalent: "q"); exit.target = self
            states[selected].statusItem?.menu = menu
            sender.performClick(nil)
            states[selected].statusItem?.menu = nil
        } else { showWindow() }
    }
    @objc func openFromMenu() { showWindow() }
    @objc func providerChanged(_ sender: NSSegmentedControl) {
        guard states.indices.contains(sender.selectedSegment) else { return }
        selected = sender.selectedSegment; render()
    }
    @objc func refreshClicked() { refresh(states[selected], usage: true, monitor: true) }
    @objc func quit() { NSApp.terminate(nil) }
    func setFeedback(_ text: String, for state: ProviderState) { state.feedback = text; render() }
    func failure(_ error: Error, for state: ProviderState? = nil) {
        setFeedback(error.localizedDescription, for: state ?? states[selected]); showWindow()
    }
    func reserveModal() -> Bool {
        guard !exiting, !promptVisible, window.attachedSheet == nil else { return false }
        promptVisible = true; render(); return true
    }
    func releaseModal() { promptVisible = false; render() }
    func perform(_ state: ProviderState, command: String, extra: [String] = [], onFailure: (() -> Void)? = nil, done: @escaping (Reply) -> Void) {
        guard !exiting, !state.busy else { onFailure?(); return }
        state.busy = true; render()
        let generation = state.generation
        DispatchQueue.global(qos: .utility).async {
            let result = Result { try self.backend.call(command, provider: state.id, extra: extra) }
            DispatchQueue.main.async {
                guard !self.exiting, generation == state.generation else { onFailure?(); return }
                state.busy = false; self.render()
                switch result { case .success(let reply): done(reply); case .failure(let error): onFailure?(); self.failure(error, for: state) }
            }
        }
    }
    @objc func togglePolicy() {
        let state = states[selected]; let command = policySwitch.state == .on ? "ui-enable" : "ui-disable"
        render()
        perform(state, command: command) { reply in state.policy = reply; self.render() }
    }
    @objc func reviewClicked() { offerReview(states[selected], manual: true) }
    func offerReview(_ state: ProviderState, manual: Bool) {
        let signature = state.monitor.text("signature")
        guard !signature.isEmpty, !state.busy, manual || !state.prompted.contains(signature), reserveModal() else { return }
        perform(state, command: "review-status", extra: ["--signature", signature], onFailure: { self.releaseModal() }) { reply in
            guard reply.flag("ok"), reply.flag("can_review"), manual || reply.flag("should_prompt") else { self.releaseModal(); return }
            state.busy = true; state.prompted.insert(signature)
            self.selected = self.states.firstIndex { $0 === state }!; self.render(); self.showWindow()
            let alert = NSAlert(); alert.messageText = state.name + "のAIレビューを開始しますか？"
            alert.informativeText = reply.text("detail") + "\n\n「はい」でTerminalを開き、対話形式でAIレビューを行います。ClaudeのAIレビューにもCodexのUsageを使います。"
            alert.addButton(withTitle: "いいえ"); alert.addButton(withTitle: "はい")
            alert.beginSheetModal(for: self.window) { response in
                self.releaseModal(); state.busy = false
                guard !self.exiting else { return }
                let yes = response == .alertSecondButtonReturn
                self.perform(state, command: "review-decide", extra: ["--signature", signature, "--decision", yes ? "yes" : "no"]) { decision in
                    if yes {
                        guard decision.flag("ok"), !decision.text("request_path").isEmpty, let actual = self.backend as? Backend else {
                            self.setFeedback("AIレビューを開始できませんでした。状態を更新してください。", for: state); return
                        }
                        do {
                            let launcher = try actual.reviewLauncher(provider: state.id, request: decision.text("request_path"))
                            let terminal = URL(fileURLWithPath: "/System/Applications/Utilities/Terminal.app")
                            NSWorkspace.shared.open([launcher], withApplicationAt: terminal, configuration: NSWorkspace.OpenConfiguration()) { _, error in
                                DispatchQueue.main.async {
                                    guard !self.exiting else { return }
                                    if let error = error { self.failure(error, for: state) }
                                    else { self.setFeedback("TerminalでAIレビューを開始しました。完了後、結果を確認してください。", for: state) }
                                }
                            }
                        } catch { self.failure(error, for: state) }
                    } else { self.setFeedback("AIレビューは開始していません。通常の監視を続けます。", for: state) }
                }
            }
        }
    }
    @objc func reportClicked() {
        let state = states[selected]
        perform(state, command: "review-latest") { reply in
            guard reply.flag("ok"), let actual = self.backend as? Backend else { self.setFeedback(reply.text("detail"), for: state); return }
            let root = (state.id == "claude" ? actual.data.appendingPathComponent("providers/claude") : actual.data).appendingPathComponent("reviews").resolvingSymlinksInPath()
            let url = URL(fileURLWithPath: reply.text("report_path")).resolvingSymlinksInPath()
            guard url.lastPathComponent == "report.md", url.deletingLastPathComponent().deletingLastPathComponent() == root else {
                self.setFeedback("レポートの保存先を確認できません。", for: state); return
            }
            NSWorkspace.shared.open(url)
        }
    }
    @objc func clientClicked() {
        let state = states[selected]
        guard !state.busy, reserveModal() else { return }
        perform(state, command: "client-list", onFailure: { self.releaseModal() }) { reply in
            let clients = reply["clients"] as? [Reply] ?? []
            let alert = NSAlert(); alert.messageText = "監視する" + state.name + "を選択"
            alert.informativeText = clients.isEmpty ? "対応するクライアントが見つかりません。VS Code拡張または公式CLIをインストールし、ログインしてください。" : "選択だけではAIは起動しません。"
            let choices = NSPopUpButton(frame: NSRect(x: 0, y: 0, width: 350, height: 28))
            for client in clients { choices.addItem(withTitle: client.text("label")) }
            if let index = clients.firstIndex(where: { $0.text("id") == reply.text("selected_id") }) { choices.selectItem(at: index) }
            alert.accessoryView = choices; alert.addButton(withTitle: "キャンセル")
            if !clients.isEmpty { alert.addButton(withTitle: "選択") }
            state.busy = true; self.render()
            alert.beginSheetModal(for: self.window) { response in
                state.busy = false; self.releaseModal()
                guard !self.exiting else { return }
                guard response == .alertSecondButtonReturn, clients.indices.contains(choices.indexOfSelectedItem) else { return }
                state.retryTimer?.invalidate(); state.retryTimer = nil
                self.perform(state, command: "client-select", extra: ["--client-id", clients[choices.indexOfSelectedItem].text("id")]) { result in
                    guard result.flag("ok") else { self.setFeedback(result.text("detail"), for: state); return }
                    state.generation += 1; state.quota = [:]; state.policy = [:]; state.monitor = [:]; state.prompted = []
                    state.feedback = ""
                    self.renderIcon(state); self.render(); self.refresh(state, usage: true, monitor: true)
                }
            }
        }
    }
    @objc func loginChanged() {
        do {
            if loginButton.state == .on { try SMAppService.mainApp.register() } else { try SMAppService.mainApp.unregister() }
            if SMAppService.mainApp.status == .requiresApproval {
                setFeedback("システム設定のログイン項目で許可してください。", for: states[selected]); SMAppService.openSystemSettingsLoginItems()
            }
        } catch { failure(error) }
        loginButton.state = SMAppService.mainApp.status == .enabled ? .on : .off
    }
}


private func versionParts(_ value: String) -> [String]? {
    let pattern = #"^v?(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)(?:-([0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*))?(?:\+[0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*)?$"#
    guard let regex = try? NSRegularExpression(pattern: pattern), let match = regex.firstMatch(in: value, range: NSRange(value.startIndex..., in: value)), match.range.length == value.utf16.count else { return nil }
    let parts = (1...4).map { i -> String in guard let range = Range(match.range(at: i), in: value) else { return "" }; return String(value[range]) }
    for part in parts[3].split(separator: ".") where part.count > 1 && part.first == "0" && part.allSatisfy({ $0.isASCII && $0.isNumber }) { return nil }
    return parts
}
func compareUpdateVersions(_ a: String, _ b: String) -> Int? {
    guard let x = versionParts(a), let y = versionParts(b) else { return nil }
    func number(_ a: String, _ b: String) -> Int { if a.count != b.count { return a.count < b.count ? -1 : 1 }; return a == b ? 0 : (a.lexicographicallyPrecedes(b) ? -1 : 1) }
    for i in 0..<3 { let n = number(x[i], y[i]); if n != 0 { return n } }
    if x[3].isEmpty || y[3].isEmpty { return x[3].isEmpty == y[3].isEmpty ? 0 : (x[3].isEmpty ? 1 : -1) }
    let p = x[3].split(separator: ".").map(String.init), q = y[3].split(separator: ".").map(String.init)
    for i in 0..<min(p.count, q.count) {
        let pn = p[i].allSatisfy { $0.isASCII && $0.isNumber }, qn = q[i].allSatisfy { $0.isASCII && $0.isNumber }
        let n = pn && qn ? number(p[i], q[i]) : pn != qn ? (pn ? -1 : 1) : (p[i] == q[i] ? 0 : (p[i].lexicographicallyPrecedes(q[i]) ? -1 : 1))
        if n != 0 { return n }
    }
    return p.count == q.count ? 0 : (p.count < q.count ? -1 : 1)
}
func selectUpdate(_ data: Data, current: String) -> String? {
    guard versionParts(current) != nil, let releases = (try? JSONSerialization.jsonObject(with: data)) as? [Any] else { return nil }
    var best: String?
    for case let release as [String: Any] in releases {
        if release["draft"] as? Bool == true { continue }
        guard let tag = release["tag_name"] as? String, compareUpdateVersions(tag, current).map({ $0 > 0 }) == true,
              best == nil || compareUpdateVersions(tag, best!).map({ $0 > 0 }) == true else { continue }
        best = tag.hasPrefix("v") ? String(tag.dropFirst()) : tag
    }
    return best
}
func updatePage(_ version: String) -> URL? {
    guard versionParts(version) != nil, !version.hasPrefix("v") else { return nil }
    return URL(string: "https://github.com/zeusu-sato/codex-usage-tray/releases/tag/v" + version)
}
private final class UpdateSessionDelegate: NSObject, URLSessionTaskDelegate {
    func urlSession(_ session: URLSession, task: URLSessionTask, willPerformHTTPRedirection response: HTTPURLResponse, newRequest request: URLRequest, completionHandler: @escaping (URLRequest?) -> Void) { completionHandler(nil) }
}
extension UsageController {
    func checkUpdate() {
        guard !exiting, !updateChecking, let current = Bundle.main.infoDictionary?["CFBundleShortVersionString"] as? String, versionParts(current) != nil else { return }
        updateChecking = true; lastUpdateCheck = Date()
        let configuration = URLSessionConfiguration.ephemeral
        configuration.httpShouldSetCookies = false; configuration.httpCookieStorage = nil; configuration.urlCredentialStorage = nil; configuration.urlCache = nil
        configuration.timeoutIntervalForRequest = 15; configuration.timeoutIntervalForResource = 15
        let session = URLSession(configuration: configuration, delegate: UpdateSessionDelegate(), delegateQueue: nil)
        var request = URLRequest(url: URL(string: "https://api.github.com/repos/zeusu-sato/codex-usage-tray/releases?per_page=30")!)
        request.httpMethod = "GET"; request.setValue("CodexUsageTray", forHTTPHeaderField: "User-Agent"); request.setValue("application/vnd.github+json", forHTTPHeaderField: "Accept")
        session.dataTask(with: request) { [weak self] data, response, error in
            let version: String?
            if error == nil, let http = response as? HTTPURLResponse, http.statusCode == 200, let data = data, data.count <= 4 * 1024 * 1024 { version = selectUpdate(data, current: current) } else { version = nil }
            DispatchQueue.main.async {
                guard let self = self, !self.exiting else { return }
                self.updateChecking = false; self.updateVersion = version
                self.updateButton.title = version.map { "v\($0) にアップデート" } ?? ""; self.updateButton.isHidden = version == nil
            }
            session.finishTasksAndInvalidate()
        }.resume()
    }
    @objc func openUpdate() {
        guard !updateInstalling, let version = updateVersion, let page = updatePage(version) else { return }
        updateInstalling = true; updateButton.title = "ダウンロード中…"; updateButton.isEnabled = false
        DispatchQueue.global(qos: .utility).async {
            let result = Result { try installUpdate(version: version) }
            DispatchQueue.main.async {
                self.updateInstalling = false; self.updateButton.isEnabled = true; self.updateButton.title = "v\(version) にアップデート"
                switch result { case .success: NSApp.terminate(nil); case .failure: NSWorkspace.shared.open(page) }
            }
        }
    }
}


func allowedUpdateURL(_ url: URL) -> Bool {
    guard url.scheme?.lowercased() == "https", url.user == nil, url.password == nil, url.port == nil, let host = url.host?.lowercased() else { return false }
    return ["github.com", "api.github.com", "objects.githubusercontent.com", "release-assets.githubusercontent.com"].contains(host)
}
private final class DownloadDelegate: NSObject, URLSessionTaskDelegate {
    func urlSession(_ session: URLSession, task: URLSessionTask, willPerformHTTPRedirection response: HTTPURLResponse, newRequest request: URLRequest, completionHandler: @escaping (URLRequest?) -> Void) {
        guard let url = request.url, allowedUpdateURL(url) else { completionHandler(nil); return }
        var clean = URLRequest(url: url); clean.setValue("CodexUsageTray", forHTTPHeaderField: "User-Agent"); completionHandler(clean)
    }
}
func downloadUpdate(_ url: URL) throws -> Data {
    guard allowedUpdateURL(url) else { throw TrayError.message("Invalid download URL") }
    let config = URLSessionConfiguration.ephemeral
    config.httpShouldSetCookies = false; config.httpCookieStorage = nil; config.urlCredentialStorage = nil; config.urlCache = nil
    config.timeoutIntervalForRequest = 30; config.timeoutIntervalForResource = 180
    let session = URLSession(configuration: config, delegate: DownloadDelegate(), delegateQueue: nil)
    defer { session.invalidateAndCancel() }
    let semaphore = DispatchSemaphore(value: 0)
    var result: Result<Data, Error> = .failure(TrayError.message("Download failed"))
    var request = URLRequest(url: url); request.setValue("CodexUsageTray", forHTTPHeaderField: "User-Agent")
    session.dataTask(with: request) { data, response, error in
        if let error = error { result = .failure(error) }
        else if let response = response as? HTTPURLResponse, response.statusCode == 200, let final = response.url, allowedUpdateURL(final), let data = data { result = .success(data) }
        semaphore.signal()
    }.resume()
    semaphore.wait(); return try result.get()
}
func verifyUpdate(_ data: Data, sums: String, filename: String) -> Bool {
    let matches = sums.split(whereSeparator: \.isNewline).compactMap { line -> String? in
        let parts = line.split(maxSplits: 1, whereSeparator: \.isWhitespace)
        guard parts.count == 2, parts[1].trimmingCharacters(in: .whitespaces).trimmingCharacters(in: CharacterSet(charactersIn: "*")) == filename else { return nil }
        return String(parts[0]).lowercased()
    }
    let digest = SHA256.hash(data: data).map { String(format: "%02x", $0) }.joined()
    return matches.count == 1 && matches[0] == digest
}
func validUpdateBundle(_ url: URL, identifier: String, version: String) -> Bool {
    guard let data = try? Data(contentsOf: url.appendingPathComponent("Contents/Info.plist")),
          let info = (try? PropertyListSerialization.propertyList(from: data, format: nil)) as? [String: Any] else { return false }
    return info["CFBundleIdentifier"] as? String == identifier && info["CFBundleShortVersionString"] as? String == version
}
func replaceUpdateBundle(_ source: URL, destination: URL, afterReplace: () throws -> Void = {}) throws {
    let fm = FileManager.default, parent = destination.deletingLastPathComponent()
    let staged = parent.appendingPathComponent(".update-" + UUID().uuidString + ".app")
    let backup = parent.appendingPathComponent(".backup-" + UUID().uuidString + ".app")
    defer { try? fm.removeItem(at: staged) }
    try fm.copyItem(at: source, to: staged); try fm.moveItem(at: destination, to: backup)
    do {
        try fm.moveItem(at: staged, to: destination)
        try afterReplace()
    } catch {
        if fm.fileExists(atPath: destination.path) { try fm.removeItem(at: destination) }
        try fm.moveItem(at: backup, to: destination); throw error
    }
    try? fm.removeItem(at: backup)
}
func installUpdate(version: String) throws {
    guard updatePage(version) != nil, let identifier = Bundle.main.bundleIdentifier else { throw TrayError.message("Invalid release") }
    #if arch(arm64)
    let arch = "arm64"
    #elseif arch(x86_64)
    let arch = "x86_64"
    #else
    throw TrayError.message("Unsupported architecture")
    #endif
    let name = "CodexUsageTray-\(version)-macos-\(arch).zip"
    let base = "https://github.com/zeusu-sato/codex-usage-tray/releases/download/v\(version)/"
    guard let zipURL = URL(string: base + name), let sumsURL = URL(string: base + "SHA256SUMS.txt") else { throw TrayError.message("Invalid URL") }
    let zip = try downloadUpdate(zipURL), sumsData = try downloadUpdate(sumsURL)
    try installUpdateArchive(zip, sumsData: sumsData, name: name, identifier: identifier, version: version, destination: Bundle.main.bundleURL) {
        let launcher = Process(); launcher.executableURL = URL(fileURLWithPath: "/bin/sh")
        launcher.arguments = ["-c", "while kill -0 \"$1\" 2>/dev/null; do sleep 1; done; /usr/bin/open -n \"$2\"", "update", String(ProcessInfo.processInfo.processIdentifier), Bundle.main.bundleURL.path]
        try launcher.run()
    }
}
func installUpdateArchive(_ zip: Data, sumsData: Data, name: String, identifier: String, version: String, destination: URL, afterReplace: () throws -> Void = {}) throws {
    guard let sums = String(data: sumsData, encoding: .utf8), verifyUpdate(zip, sums: sums, filename: name) else { throw TrayError.message("Checksum mismatch") }
    let fm = FileManager.default, temp = fm.temporaryDirectory.appendingPathComponent(UUID().uuidString)
    try fm.createDirectory(at: temp, withIntermediateDirectories: true); defer { try? fm.removeItem(at: temp) }
    let archive = temp.appendingPathComponent(name), extracted = temp.appendingPathComponent("extracted")
    try zip.write(to: archive); try fm.createDirectory(at: extracted, withIntermediateDirectories: true)
    let ditto = Process(); ditto.executableURL = URL(fileURLWithPath: "/usr/bin/ditto"); ditto.arguments = ["-x", "-k", archive.path, extracted.path]
    try ditto.run(); ditto.waitUntilExit()
    guard ditto.terminationStatus == 0 else { throw TrayError.message("Extraction failed") }
    let apps = try fm.contentsOfDirectory(at: extracted, includingPropertiesForKeys: nil).filter { $0.pathExtension == "app" }
    guard apps.count == 1, validUpdateBundle(apps[0], identifier: identifier, version: version) else { throw TrayError.message("Invalid bundle") }
    try replaceUpdateBundle(apps[0], destination: destination, afterReplace: afterReplace)
}
