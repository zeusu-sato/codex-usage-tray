import AppKit
import CryptoKit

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
