import AppKit
import CryptoKit

final class FixtureBackend: BackendCalling {
    var calls: [String] = []
    var enabled: [String: Bool] = [:]
    var resetAt: Double?
    var failAntigravity = false
    var throwAntigravity = false
    var delayedCommand = ""
    var gate: DispatchSemaphore?
    let lock = NSLock()
    func call(_ command: String, provider: String, extra: [String]) throws -> Reply {
        lock.lock(); calls.append(command + ":" + provider)
        let pause = command == delayedCommand ? gate : nil; lock.unlock()
        if let pause = pause, pause.wait(timeout: .now() + 5) != .success { throw TrayError.message("Fixture gate timed out") }
        lock.lock(); defer { lock.unlock() }
        if command == "usage-check" && provider == "antigravity" && throwAntigravity { throw TrayError.message("fixture failure") }
        if command == "usage-check" && provider == "antigravity" && failAntigravity { return ["ok": false, "stale": true] }
        switch command {
        case "usage-check": return ["next_reset_at": resetAt as Any, "ok": true, "stale": false, "blocked": false, "remaining_percent": provider == "codex" ? 68 : 24,
            "title": "Usage 残り " + (provider == "codex" ? "68%" : "24%"), "detail": "Weekly: 残り" + (provider == "codex" ? "68%" : "24%") + " · リセット 09/15 15:29 JST\nテスト用データです。",
            "checked_label": "最終取得: Demo", "tooltip": provider + " Demo quota",
            "forecast": ["status": provider == "codex" ? "comfortable" : "tight", "title": provider == "codex" ? "余裕あり" : "ペース注意",
                         "detail": "最近の利用ペースから計算した目安です。今後の利用量で変わります。"]]
        case "monitor-check": return ["ok": true, "alert": false, "mismatch": false, "signature": String(repeating: "a", count: 64),
            "title": "監視の基準と一致しています", "detail": "対象: VS Code", "baseline_label": "監視開始時: Demo", "current_label": "現在: Demo"]
        case "ui-enable": enabled[provider] = true
        case "ui-disable": enabled[provider] = false
        case "ui-status": break
        case "review-status": return ["ok": true, "can_review": false, "should_prompt": false]
        default: throw TrayError.message("Unexpected fixture command: " + command)
        }
        return ["ok": true, "enabled": enabled[provider] ?? false, "can_enable": true,
                "title": "追加対策の候補があります", "detail": "これはテスト用データです。実際の設定は変更しません。", "tooltip": "Policy tooltip"]
    }
    func count(_ command: String) -> Int { lock.lock(); defer { lock.unlock() }; return calls.filter { $0.hasPrefix(command + ":") }.count }
}

func require(_ condition: @autoclosure () -> Bool, _ message: String) throws {
    if !condition() { throw TrayError.message("Self-test: " + message) }
}

func spinUntil(_ condition: () -> Bool) throws {
    let deadline = Date().addingTimeInterval(8)
    while !condition() && Date() < deadline { RunLoop.current.run(until: Date().addingTimeInterval(0.02)) }
    try require(condition(), "async operation timed out")
}

func savePNG(_ image: NSImage, _ destination: URL) throws {
    guard let tiff = image.tiffRepresentation, let bitmap = NSBitmapImageRep(data: tiff), let bytes = bitmap.representation(using: .png, properties: [:]) else {
        throw TrayError.message("Cannot render PNG")
    }
    try bytes.write(to: destination)
}

func runSelfTests(output: URL) throws {
    try require(compareUpdateVersions("v1.0.0-alpha.2", "1.0.0-alpha.10") == -1, "Prerelease numeric order")
    try require(compareUpdateVersions("1.0.0", "1.0.0-rc.1") == 1, "Stable version order")
    try require(compareUpdateVersions("01.0.0", "1.0.0") == nil, "Invalid version rejected")
    let releases = Data(#"[{"tag_name":"v9.0.0","draft":true},{"tag_name":"v1.1.0-rc.1","prerelease":true},{"tag_name":"v1.0.1"}]"#.utf8)
    try require(selectUpdate(releases, current: "1.0.0") == "1.1.0-rc.1", "Release selection")
    try require(updatePage("1.2.3")?.absoluteString == "https://github.com/zeusu-sato/codex-usage-tray/releases/tag/v1.2.3", "Release URL")
    try require(updatePage("1.2.3/../../evil") == nil && updatePage("1.2.3?x=1") == nil, "Invalid release URL rejected")
    try require(allowedUpdateURL(URL(string: "https://github.com/a")!), "Allowed host")
    try require(!allowedUpdateURL(URL(string: "https://github.com.evil.example/a")!) && !allowedUpdateURL(URL(string: "http://github.com/a")!), "Rejected host")
    let bytes = Data("abc".utf8), sum = "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad  update.zip"
    try require(verifyUpdate(bytes, sums: sum, filename: "update.zip"), "SHA256 verified")
    try require(!verifyUpdate(Data("bad".utf8), sums: sum, filename: "update.zip") && !verifyUpdate(bytes, sums: sum, filename: "other.zip"), "SHA256 mismatch rejected")
    let fm = FileManager.default, root = output.appendingPathComponent("update-fixture")
    try? fm.removeItem(at: root); try fm.createDirectory(at: root, withIntermediateDirectories: true)
    defer { try? fm.removeItem(at: root) }
    let source = root.appendingPathComponent("new.app"), destination = root.appendingPathComponent("old.app")
    for (url, version) in [(source, "2.0.0"), (destination, "1.0.0")] {
        let contents = url.appendingPathComponent("Contents"); try fm.createDirectory(at: contents, withIntermediateDirectories: true)
        let plist: [String: Any] = ["CFBundleIdentifier": "test.update", "CFBundleShortVersionString": version]
        try PropertyListSerialization.data(fromPropertyList: plist, format: .xml, options: 0).write(to: contents.appendingPathComponent("Info.plist"))
    }
    try require(validUpdateBundle(source, identifier: "test.update", version: "2.0.0"), "Bundle validated")
    try require(!validUpdateBundle(source, identifier: "wrong", version: "2.0.0") && !validUpdateBundle(source, identifier: "test.update", version: "3.0.0"), "Invalid bundle rejected")
    do { try replaceUpdateBundle(source, destination: destination) { throw TrayError.message("fixture") }; throw TrayError.message("Rollback not tested") } catch {}
    try require(validUpdateBundle(destination, identifier: "test.update", version: "1.0.0"), "Rollback restored old bundle")
    let archive = root.appendingPathComponent("fixture.zip")
    let zipProcess = Process(); zipProcess.executableURL = URL(fileURLWithPath: "/usr/bin/ditto")
    zipProcess.arguments = ["-c", "-k", "--keepParent", source.path, archive.path]
    try zipProcess.run(); zipProcess.waitUntilExit()
    try require(zipProcess.terminationStatus == 0, "Fixture ZIP created")
    let archiveData = try Data(contentsOf: archive)
    let digest = SHA256.hash(data: archiveData).map { String(format: "%02x", $0) }.joined()
    try installUpdateArchive(archiveData, sumsData: Data((digest + "  fixture.zip\n").utf8), name: "fixture.zip", identifier: "test.update", version: "2.0.0", destination: destination)
    try require(validUpdateBundle(destination, identifier: "test.update", version: "2.0.0"), "ZIP verified and replacement installed")
    try require(usageWindowTitle("0.5.1") == "Codex + Claude + Antigravity Usage 0.5.1", "Versioned window title")
    try require(usageWindowTitle(nil) == "Codex + Claude + Antigravity Usage", "Window title without version")
    try require(usageWindowTitle("") == "Codex + Claude + Antigravity Usage", "Window title with empty version")
    try FileManager.default.createDirectory(at: output, withIntermediateDirectories: true)
    let fixture = FixtureBackend()
    let controller = UsageController(backend: fixture)
    controller.buildWindow()
    controller.installStatusItems()
    defer { controller.applicationWillTerminate(Notification(name: NSApplication.willTerminateNotification)) }
    try require(controller.states.allSatisfy { $0.statusItem?.button != nil }, "Three actual menu-bar status items created")
    try require(controller.states[0].statusItem !== controller.states[1].statusItem && controller.states[1].statusItem !== controller.states[2].statusItem && controller.states[0].statusItem !== controller.states[2].statusItem, "Distinct provider status items")
    try require(controller.states.enumerated().allSatisfy { $0.element.statusItem?.button?.tag == $0.offset }, "Provider tray targets")
    controller.refreshAll(usage: true, monitor: true)
    try spinUntil { controller.states.allSatisfy { !$0.busy && !$0.quota.isEmpty } }
    fixture.lock.lock(); fixture.resetAt = Date().timeIntervalSince1970 + 5; fixture.lock.unlock()
    let beforeReset = fixture.count("usage-check")
    controller.refresh(controller.states[0], usage: true, monitor: false)
    try spinUntil { !controller.states[0].busy }
    guard let resetTimer = controller.states[0].resetTimer else { throw TrayError.message("Reset timer missing") }
    try require(resetTimer.fireDate.timeIntervalSinceNow >= 29, "Reset timer respects refresh throttle")
    fixture.lock.lock(); fixture.resetAt = nil; fixture.lock.unlock()
    resetTimer.fire()
    try spinUntil { fixture.count("usage-check") >= beforeReset + 2 && !controller.states[0].busy }
    try require(controller.states[0].resetTimer == nil, "Reset refresh is one-shot")
    fixture.lock.lock(); let antiCalls = fixture.calls.filter { $0.hasSuffix(":antigravity") }; fixture.lock.unlock()
    try require(!antiCalls.isEmpty && antiCalls.allSatisfy { $0 == "usage-check:antigravity" }, "Antigravity only requests usage")
    let retryState = controller.states[2]
    fixture.lock.lock(); fixture.throwAntigravity = true; fixture.lock.unlock()
    controller.refresh(retryState, usage: true, monitor: false)
    try spinUntil { !retryState.busy }
    try require(retryState.remaining == 24 && retryState.retryTimer != nil, "Failed Antigravity refresh preserves the previous value and schedules a retry")
    try require(retryState.feedback.isEmpty, "Preserved value does not display the failure")
    guard let retryTimer = retryState.retryTimer else { throw TrayError.message("Retry timer missing") }
    try require(retryTimer.fireDate.timeIntervalSinceNow >= 44, "Retry waits 45 seconds")
    retryTimer.fire()
    try spinUntil { !retryState.busy }
    try require(!retryState.feedback.isEmpty, "Failed retry displays the failure")
    try require(retryState.remaining == nil && retryState.retryTimer == nil, "Failed retry clears the value and does not schedule another retry")
    fixture.lock.lock(); fixture.throwAntigravity = false; fixture.lock.unlock()
    controller.refresh(retryState, usage: true, monitor: false)
    try spinUntil { !retryState.busy }
    controller.selector.selectedSegment = 2; controller.providerChanged(controller.selector)
    try require(controller.policyRows.allSatisfy { $0.isHidden }, "Antigravity policy controls hidden")
    controller.selector.selectedSegment = 0; controller.providerChanged(controller.selector)
    try require(controller.remaining.stringValue == "68%" && controller.usageTitle.isHidden, "Codex remaining without duplicate title")
    try require(controller.monitorDetail.stringValue.isEmpty && controller.monitorDetail.isHidden, "Normal monitor text hidden")
    try require(controller.clientButton.toolTip?.contains("監視の基準と一致しています") == true, "Monitor tooltip displayed")
    try require(controller.policyDetail.toolTip == "Policy tooltip", "Policy tooltip displayed")
    try require(controller.forecastTitle.toolTip == "最近の利用ペースから計算した目安です。今後の利用量で変わります。", "Forecast explanation is a tooltip")
    controller.states[0].quota["note"] = "Note"
    controller.states[0].quota["scope"] = "Scope"
    controller.render()
    try require(controller.quotaDetail.toolTip == "Note\nScope" && controller.usageTitle.toolTip == "Note\nScope", "Quota note and scope appear on both tooltips")
    let changed = controller.states[0]
    changed.monitor = ["ok": true, "mismatch": true, "policy_stopped": false, "title": "Codexの変更を検知しました", "detail": "旧対策は停止します。",
                       "baseline_label": "監視開始時: A", "current_label": "現在: B", "checked_label": "最終確認: C"]
    controller.render()
    try require(controller.monitorTitle.isHidden && controller.monitorDetail.isHidden, "Version change without a policy stays a tooltip")
    try require(controller.clientButton.toolTip?.contains("旧対策は停止します。") == true, "Version change tooltip displayed")
    changed.monitor["policy_stopped"] = true
    controller.render()
    try require(controller.monitorTitle.stringValue == "Codexの変更を検知しました" && controller.monitorDetail.stringValue == "現在: B", "Stopped policy shows a short notice")
    changed.monitor = ["ok": true, "alert": false, "mismatch": false, "signature": String(repeating: "a", count: 64),
                       "title": "監視の基準と一致しています", "detail": "対象: VS Code", "baseline_label": "監視開始時: Demo", "current_label": "現在: Demo"]
    controller.render()
    controller.selector.selectedSegment = 2; controller.providerChanged(controller.selector)
    let anti = controller.states[2]
    let savedAntiQuota = anti.quota
    anti.quota = ["ok": true, "stale": false, "remaining_percent": 94.24, "title": "Usage ?? 94.24%"]
    controller.render(); controller.renderIcon(anti)
    try require(controller.remaining.stringValue == "94%", "Antigravity fractional quota is floored")
    try require(anti.statusItem?.button?.accessibilityLabel()?.contains("94%") == true, "Antigravity accessibility quota is floored")
    anti.quota = ["ok": false, "stale": true, "title": "初期設定が済んでいません", "note": "初期設定の確認が必要です。"]
    controller.render()
    try require(!controller.usageTitle.isHidden && controller.usageTitle.stringValue == "初期設定が済んでいません", "Antigravity setup title displayed")
    try require(controller.usageTitle.toolTip == "初期設定の確認が必要です。" && controller.quotaDetail.toolTip == "初期設定の確認が必要です。", "Antigravity setup note displayed on tooltips")
    anti.quota = savedAntiQuota
    controller.selector.selectedSegment = 1; controller.providerChanged(controller.selector)
    try require(controller.remaining.stringValue == "24%" && controller.usageTitle.isHidden, "Claude selection without duplicate title")
    controller.policySwitch.state = .on; controller.togglePolicy()
    try spinUntil { !controller.states[1].busy }
    try require(controller.states[1].policy.flag("enabled"), "Claude toggle enabled")
    try require(!controller.states[0].policy.flag("enabled"), "Codex policy isolation")
    controller.policySwitch.state = .off; controller.togglePolicy()
    try spinUntil { !controller.states[1].busy }
    try require(!controller.states[1].policy.flag("enabled"), "Claude toggle disabled")
    fixture.delayedCommand = "review-status"; fixture.gate = DispatchSemaphore(value: 0)
    controller.offerReview(controller.states[0], manual: true)
    controller.offerReview(controller.states[1], manual: true)
    controller.clientClicked()
    try require(controller.promptVisible && !controller.states[1].busy, "Modal reserved before asynchronous provider replies")
    try spinUntil { fixture.count("review-status") == 1 }
    try require(fixture.count("client-list") == 0, "Client sheet cannot race review confirmation")
    fixture.gate?.signal()
    try spinUntil { !controller.promptVisible && !controller.states[0].busy }
    fixture.delayedCommand = "ui-status"; fixture.gate = DispatchSemaphore(value: 0)
    var appliedLate = false, cancelledLate = false
    let state = controller.states[1]
    controller.perform(state, command: "ui-status", onFailure: { cancelledLate = true }) { _ in appliedLate = true }
    state.generation += 1; state.busy = false
    fixture.gate?.signal()
    try spinUntil { cancelledLate }
    try require(!appliedLate, "Reply from a previous client generation was discarded")
    fixture.delayedCommand = ""; fixture.gate = nil
    controller.setFeedback("Codex fixture message", for: controller.states[0])
    try require(controller.feedback.stringValue.isEmpty, "Inactive provider feedback does not leak into current tab")
    controller.states[0].feedback = ""
    let stale = ProviderState("codex"); stale.quota = ["ok": true, "stale": true, "remaining_percent": 93]
    try require(stale.remaining == nil, "Stale reading hidden")
    stale.quota = ["ok": true, "remaining_percent": true]
    try require(stale.remaining == nil, "Boolean is not a quota")
    let credit: Reply = ["kind": "codex_credits", "tray_text": "61k", "amount_known": true,
                         "title": "Credit 利用中", "summary": "残り 47,466 クレジット"]
    let savedQuota = state.quota
    let unavailableQuotas: [Reply] = [
        ["ok": false, "forecast": ["title": "未確認"]],
        ["ok": true, "stale": true, "forecast": ["title": "未確認"]],
        ["ok": false]
    ]
    for quota in unavailableQuotas {
        state.quota = quota; controller.render()
        try require(controller.forecastTitle.stringValue == "予測: 未確認", "Unavailable forecast matches Windows")
    }
    state.quota = ["ok": false, "blocked": true]; controller.render()
    try require(controller.forecastTitle.stringValue == "予測: 利用制限中", "Blocked forecast matches Windows")
    try require(controller.forecastTitle.toolTip?.contains("利用制限") == true, "Blocked forecast explanation is a tooltip")
    state.quota = ["ok": true, "remaining_percent": 0]; controller.render()
    try require(controller.forecastTitle.stringValue == "予測: 残量なし", "Zero forecast matches Windows")
    try require(controller.forecastTitle.toolTip?.contains("0%") == true, "Zero forecast explanation is a tooltip")
    state.quota = ["ok": false, "blocked": true, "stale": true, "title": "Usage 未確認"]; controller.render()
    try require(!controller.usageTitle.isHidden && controller.usageTitle.stringValue == "Usage 未確認", "Unavailable title displayed")
    try require(controller.forecastTitle.stringValue == "予測: 未確認", "Stale blocked forecast matches Windows")
    state.quota = ["ok": true, "remaining_percent": 0, "credit": credit, "detail": credit.text("summary"), "tooltip": "Credit 利用中",
                   "forecast": ["status": "unavailable", "title": "未確認", "detail": "pending"]]
    controller.render(); controller.renderIcon(state)
    try require(state.credit != nil && state.remaining == 0, "Credit parsed without changing remaining")
    try require(controller.remaining.stringValue == credit.text("title"), "Credit title displayed")
    try require(controller.quotaDetail.stringValue == credit.text("summary") && controller.usageTitle.isHidden, "Credit summary displayed without duplicate title")
    try require(controller.forecastTitle.stringValue.isEmpty && controller.forecastTitle.isHidden, "Credit forecast hidden")
    try require(state.statusItem?.button?.toolTip?.contains("Credit 利用中") == true, "Credit tooltip displayed")
    try require(controller.remaining.textColor == TrayImage.creditColor, "Credit window color")
    for status in ["comfortable", "tight", "at_risk", "unavailable"] {
        try require(TrayImage.creditColor != TrayImage.color(50, status), "Credit color differs from usage colors")
    }
    for text in ["0", "999", "1k", "99k", ".9M", "1M", "99M", ".1G", ".9G", "1G", "99G", "812", "61k", ".1M", "∞", "¤", "688"] {
        let font = TrayImage.textFont(text)
        try require((text as NSString).size(withAttributes: [.font: font]).width <= 30, "Credit text fits 32pt icon")
        var sample = credit; sample["tray_text"] = text
        state.quota["credit"] = sample
        try require(state.credit != nil, "Valid credit text accepted")
        try savePNG(TrayImage.make(provider: "codex", remaining: 0, status: "unavailable", includeSymbol: false, credit: sample),
                    output.appendingPathComponent("icon-credit-\(text).png"))
    }
    let invalidCredits: [(String, Any)] = [("tray_text", ""), ("tray_text", "123456"), ("tray_text", "$688"), ("tray_text", "$1.2k"),
                         ("tray_text", "999k"), ("tray_text", "1.2M"), ("tray_text", "1000"), ("tray_text", "1B"), ("tray_text", 12),
                         ("title", NSNull()), ("summary", 12), ("amount_known", 1), ("kind", "other")]
    for (key, value) in invalidCredits {
        var invalid = credit; invalid[key] = value; state.quota["credit"] = invalid
        controller.render()
        try require(state.credit == nil && state.remaining == nil && controller.remaining.stringValue == "?", "Invalid credit hidden")
    }
    state.quota["credit"] = NSNull()
    try require(state.credit == nil && state.remaining == 0, "Null credit uses usage mode")
    state.quota.removeValue(forKey: "credit")
    try require(state.credit == nil && state.remaining == 0, "Missing credit uses usage mode")
    state.quota = savedQuota; controller.render()
    try require(!controller.forecastTitle.isHidden, "Forecast restored after Credit")
    for id in ["codex", "claude", "antigravity"] { for value in [0.0, 8, 11, 68, 88, 100] {
        try savePNG(TrayImage.make(provider: id, remaining: value, status: "comfortable", includeSymbol: false), output.appendingPathComponent("icon-\(id)-\(Int(value)).png"))
    } }
    try savePNG(TrayImage.make(provider: "codex", remaining: nil, status: "unavailable", includeSymbol: false), output.appendingPathComponent("icon-unavailable.png"))
    for index in 0...1 {
        controller.selected = index; controller.render(); controller.window.contentView?.layoutSubtreeIfNeeded()
        guard let view = controller.window.contentView, let image = view.bitmapImageRepForCachingDisplay(in: view.bounds) else { throw TrayError.message("Cannot capture native window") }
        view.cacheDisplay(in: view.bounds, to: image)
        if let bytes = image.representation(using: .png, properties: [:]) { try bytes.write(to: output.appendingPathComponent("window-\(controller.states[index].id).png")) }
        let toggleFrame = controller.policySwitch.convert(controller.policySwitch.bounds, to: view)
        let textFrame = controller.policyTitle.convert(controller.policyTitle.bounds, to: view)
        try require(!toggleFrame.intersects(textFrame), "Toggle obscures text")
        try require(toggleFrame.width >= 30, "Native switch has usable size")
    }
    try require(!fixture.calls.contains(where: { $0.hasPrefix("review-run") || $0.hasPrefix("review-decide") }), "Routine UI started AI")
    try require(Backend.shellQuote("a'b $(x)") == "'a'\"'\"'b $(x)'", "Literal shell quoting")
    try runProcessSelfTests()
    controller.window.orderOut(nil)
    print("PASS: three menu-bar items, provider isolation, modal reservation, stale callback rejection, process timeout/shutdown, instance lock, no routine AI, review quoting")
}

func runProcessSelfTests() throws {
    let temporary = FileManager.default.temporaryDirectory.appendingPathComponent("usage-native-test-" + UUID().uuidString)
    try FileManager.default.createDirectory(at: temporary, withIntermediateDirectories: true)
    defer { try? FileManager.default.removeItem(at: temporary) }
    let instancePath = temporary.appendingPathComponent("instance.lock").path
    let first = usage_instance_lock(instancePath)
    try require(first >= 0, "First instance lock")
    let second = usage_instance_lock(instancePath)
    if second >= 0 { close(second) }
    close(first)
    try require(second < 0, "Concurrent instance rejected")
    let reopened = usage_instance_lock(instancePath)
    try require(reopened >= 0, "Instance lock released on close")
    close(reopened)
    let successful = Backend(executable: URL(fileURLWithPath: "/bin/sh"), data: temporary,
                             prefix: ["-c", "printf '{\"ok\":true}\\n'"], timeoutSeconds: 2, terminationGrace: 0.1)
    let successfulReply = try successful.call("usage-check", provider: "codex")
    try require(successfulReply.flag("ok"), "Native pipe JSON reply")
    for command in ["review-run", "unrecognized-command"] {
        var rejected = false
        do { _ = try successful.call(command, provider: "codex") } catch { rejected = true }
        try require(rejected, "Routine allowlist rejected " + command)
    }
    let child = try Child(executable: URL(fileURLWithPath: "/bin/sh"), arguments: ["-c", "exit 7"])
    try require(child.wait() == 7 && child.wait() == 7, "Wait results are cached atomically")
    child.stop(force: true); try child.output.close()
    let hanging = Backend(executable: URL(fileURLWithPath: "/bin/sh"), data: temporary,
                          prefix: ["-c", "trap '' TERM; while :; do sleep 1; done"], timeoutSeconds: 0.1, terminationGrace: 0.1)
    var timedOut = false
    let started = Date()
    do { _ = try hanging.call("usage-check", provider: "codex") } catch { timedOut = true }
    try require(timedOut && Date().timeIntervalSince(started) < 3, "Ignoring TERM still has a bounded group timeout")
    let ready = temporary.appendingPathComponent("ready")
    let stopping = Backend(executable: URL(fileURLWithPath: "/bin/sh"), data: temporary,
                           prefix: ["-c", "trap '' TERM; : > " + Backend.shellQuote(ready.path) + "; while :; do sleep 1; done"],
                           timeoutSeconds: 10, terminationGrace: 0.1)
    let completed = DispatchSemaphore(value: 0)
    DispatchQueue.global().async { _ = try? stopping.call("usage-check", provider: "claude"); completed.signal() }
    try spinUntil { FileManager.default.fileExists(atPath: ready.path) }
    stopping.shutdown()
    try require(completed.wait(timeout: .now() + 2) == .success, "Application exit reaps active backends and pipe descendants")
    var closed = false
    do { _ = try stopping.call("ui-status", provider: "claude") } catch { closed = true }
    try require(closed, "No backend launches after shutdown")
    let request = temporary.appendingPathComponent("reviews/approved/request.json")
    try FileManager.default.createDirectory(at: request.deletingLastPathComponent(), withIntermediateDirectories: true)
    try Data("{}".utf8).write(to: request)
    let launcher = try successful.reviewLauncher(provider: "codex", request: request.path)
    let permissions = try FileManager.default.attributesOfItem(atPath: launcher.path)[.posixPermissions] as? NSNumber
    try require(permissions?.intValue == 0o700, "Review launcher is private and executable")
    var escaped = false
    do { _ = try successful.reviewLauncher(provider: "claude", request: request.path) } catch { escaped = true }
    try require(escaped, "Review launcher cannot cross provider folders")
}
