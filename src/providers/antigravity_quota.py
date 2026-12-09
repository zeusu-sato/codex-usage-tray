from datetime import datetime
from pathlib import Path
import re
import math
import secrets
import subprocess
import time

import client_registry
import quota_monitor as quota
import usage_forecast
from providers.claude_quota import align_reset_history
from quota_support.antigravity_screen import parse_screen
from quota_support.codex_reply import JST, number, reset_time, stale_note
from storage import read_json, write_json

SCOPE = "対象: Gemini の5時間枠と週間枠。Claude/GPT の枠は一覧だけに表示します。"
REASONS = {
    "client_unavailable": "Antigravity CLI が見つかりません。agy をインストールしてログインしてください。",
    "not_logged_in": "agy にログインしていません。ターミナルで agy を起動してログインしてください。",
    "setup_required": "agy の初期設定が済んでいません。ターミナルで agy を一度起動して設定してください。",
    "incompatible_screen": "Antigravity CLI の画面が対応形式と一致しません。続く場合はアプリの更新が必要です。",
    "usage_screen_missing": "Antigravity CLI の画面が対応形式と一致しません。続く場合はアプリの更新が必要です。",
}
DETAILS = {"account_format", "duplicate_group", "duplicate_limit", "percent_format",
           "duplicate_refresh", "refresh_format", "refresh_range", "missing_account",
           "missing_group", "missing_limit", "missing_entry"}
DEADLINE = 50
STALL_PHASES = {"prompt_wait", "usage_echo", "usage_screen"}


def stall_valid(stall):
    """Only fixed phase names and bounded numbers may be stored."""
    def secs(value):
        return type(value) in (int, float) and math.isfinite(value) and 0 <= value <= DEADLINE + 10
    def count(value, top):
        return type(value) is int and 0 <= value <= top
    return (isinstance(stall, dict) and set(stall) == {"phase", "phase_secs", "idle_secs", "groups", "limits"}
            and stall["phase"] in STALL_PHASES and secs(stall["phase_secs"]) and secs(stall["idle_secs"])
            and count(stall["groups"], 2) and count(stall["limits"], 4))


def validate(snapshot):
    if snapshot is None:
        return
    if not isinstance(snapshot, dict) or set(snapshot) != {"windows", "other_windows", "blocked", "credit"} or snapshot["blocked"] is not False or snapshot["credit"] is not None:
        raise ValueError("Invalid snapshot")
    for key in ("windows", "other_windows"):
        windows = snapshot[key]
        if not isinstance(windows, list) or len(windows) != 2:
            raise ValueError("Invalid windows")
        for window, kind, duration in zip(windows, ("primary", "secondary"), (300, 10080)):
            if not isinstance(window, dict) or set(window) != {"kind", "duration_mins", "remaining_percent", "resets_at"} or window["kind"] != kind or window["duration_mins"] != duration or not 0 <= number(window["remaining_percent"]) <= 100:
                raise ValueError("Invalid window")
            reset_time(window["resets_at"])


def response(cache, now, folder=None):
    snapshot = cache.get("snapshot")
    validate(snapshot)
    result = quota.reply(cache, now)
    for key in ("title", "note"):
        result[key] = result[key].replace("Codex", "Antigravity")
    result["tooltip"] = result["tooltip"].replace("Codex ", "Gemini " if snapshot and not result["stale"] else "Antigravity ")
    if result["forecast"]["window_label"]:
        label = result["forecast"]["window_label"]
        result["forecast"]["window_label"] = "Gemini " + label
        result["tooltip"] = result["tooltip"].replace("(" + label + ")", "(Gemini " + label + ")")
    if snapshot and not result["stale"]:
        result["next_reset_at"] = min((w["resets_at"] for w in snapshot["windows"] + snapshot["other_windows"] if w["resets_at"] is not None and w["resets_at"] > now.timestamp()), default=None)
    result["scope"] = SCOPE
    if snapshot:
        lines = []
        for group, windows in (("Gemini", snapshot["windows"]), ("Claude/GPT", snapshot["other_windows"])):
            for window, label in ((windows[1], "Weekly"), (windows[0], "5時間枠")):
                line = f'{group} {label}: 残り {int(window["remaining_percent"])}%'
                if window["resets_at"] is not None:
                    line += "  ·  リセット " + datetime.fromtimestamp(window["resets_at"], JST).strftime("%m/%d %H:%M JST")
                lines.append(line)
        result["detail"] = "\n".join(lines)
    if not result["stale"] and result["remaining_percent"] is not None:
        result["title"] = f'Usage 残り {int(result["remaining_percent"])}%'
    if result["stale"]:
        if cache.get("error") == "setup_required":
            result["title"] = "初期設定が済んでいません"
        reason = REASONS.get(cache.get("error"), "Antigravity CLI から残量を読み取れませんでした。")
        if cache.get("error") == "setup_required" and folder is not None:
            reason = f"agy の初期設定が済んでいません。アプリ専用の {Path(folder) / 'agy-workspace'} で agy を一度起動し、表示に従って設定してください。"
        result["note"] = stale_note(bool(snapshot), reason)
    result["tooltip"] = result["tooltip"][:63]
    return result


def quota_command(folder, now, started=None):
    started = time.monotonic() if started is None else started
    folder = Path(folder)
    with quota.quota_lock(folder):
        cache = {"schema_version": 2}
        try:
            existing = read_json(folder / "quota-state.json", {})
            if existing.get("schema_version") == 2:
                response(existing, now)
                cache = existing
            allowed = set(REASONS) | {"timeout", "process_exit", "pty_unavailable", "unavailable", "unexpected"}
            failures = cache.get("failures")
            cleaned = []
            if isinstance(failures, list):
                for item in failures[-20:]:
                    if not isinstance(item, dict) or set(item) not in ({"at", "error", "detail"}, {"at", "error", "detail", "stall"}):
                        continue
                    if "stall" in item and (item["error"] != "timeout" or not stall_valid(item["stall"])):
                        continue
                    try:
                        timestamp = datetime.fromisoformat(item["at"])
                        if timestamp.isoformat() != item["at"]:
                            continue
                    except (TypeError, ValueError):
                        continue
                    if not isinstance(item["error"], str) or item["error"] not in allowed or (item["detail"] is not None and (not isinstance(item["detail"], str) or (not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]{0,63}", item["detail"]) if item["error"] == "unexpected" else item["detail"] not in DETAILS))):
                        continue
                    cleaned.append(item)
            if "failures" in cache:
                cache["failures"] = cleaned
            client = client_registry.current_identity(folder)
            source = client_registry.fingerprint(client)
            attempted = datetime.fromisoformat(cache["attempted_at"]) if cache.get("attempted_at") else None
            if cache.get("source") == source and attempted and attempted.tzinfo and 0 <= (now - attempted).total_seconds() < quota.MIN_REFRESH_SECONDS:
                return response(cache, now, folder)
            if cache.get("source") != source:
                cache = {"schema_version": 2, "failures": cache.get("failures", [])}
            cache.update(source=source, attempted_at=now.isoformat(), last_ok=False)
            write_json(folder / "quota-state.json", cache)
            if DEADLINE - (time.monotonic() - started) < 8:
                raise quota.QuotaError("timeout")
            salt = cache.get("scope_salt")
            try:
                if not isinstance(salt, str) or len(bytes.fromhex(salt)) != 32:
                    raise ValueError()
            except ValueError:
                salt = secrets.token_hex(32)
                cache.pop("history", None)
                cache.pop("account_scope", None)
            cache["scope_salt"] = salt
            workspace = folder / "agy-workspace"
            workspace.mkdir(parents=True, exist_ok=True)
            from quota_support import agy_session
            remaining = DEADLINE - (time.monotonic() - started)
            if remaining < 3:
                raise quota.QuotaError("timeout")
            payload = parse_screen(agy_session.capture_usage_screen(client["binary_path"], str(workspace), timeout=remaining), bytes.fromhex(salt))
            captured_at = now.timestamp() + time.monotonic() - started
            def windows(group):
                result = []
                for name, kind, duration in (("five_hour", "primary", 300), ("weekly", "secondary", 10080)):
                    entry = payload["groups"][group][name]
                    minutes = entry["refresh_minutes"]
                    reset = None if minutes is None else math.ceil(captured_at + (minutes + 1) * 60)
                    result.append({"kind": kind, "duration_mins": duration, "remaining_percent": entry["remaining_percent"], "resets_at": reset})
                return result
            snapshot = {"windows": windows("gemini"), "other_windows": windows("claude_gpt"), "blocked": False, "credit": None}
            scope = payload["scope_key"]
            if cache.get("account_scope") != scope:
                cache.pop("history", None)
            else:
                cache["history"] = align_reset_history(cache.get("history"), snapshot["windows"], now.timestamp())
            cache["history"] = usage_forecast.record(cache.get("history"), snapshot["windows"], now.timestamp())
            cache.update(snapshot=snapshot, account_scope=scope, fetched_at=now.isoformat(), last_ok=True)
            cache.pop("error", None)
            cache.pop("error_detail", None)
        except Exception as error:
            code = "client_unavailable" if isinstance(error, client_registry.ClientError) else str(error) if isinstance(error, quota.QuotaError) else "unavailable" if isinstance(error, (OSError, ValueError, TypeError, KeyError, AttributeError, OverflowError, subprocess.SubprocessError, ImportError)) else "unexpected"
            if code == "usage_screen_missing" and time.monotonic() - started >= DEADLINE:
                code = "timeout"
            allowed = set(REASONS) | {"timeout", "process_exit", "pty_unavailable", "unexpected"}
            code = code if code in allowed else "unavailable"
            detail = error.detail if isinstance(error, quota.QuotaError) and isinstance(error.detail, str) and error.detail in DETAILS and code == "incompatible_screen" else type(error).__name__ if code == "unexpected" and type(error).__module__ == "builtins" and re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]{0,63}", type(error).__name__) else None
            cache.update(attempted_at=now.isoformat(), last_ok=False, error=code)
            cache.pop("error_detail", None)
            if detail and code == "incompatible_screen":
                cache["error_detail"] = detail
            failures = cache.get("failures")
            if not isinstance(failures, list):
                failures = []
            record = {"at": now.isoformat(), "error": code, "detail": detail}
            stall = getattr(error, "stall", None)
            if code == "timeout" and stall_valid(stall):
                record["stall"] = stall
            cache["failures"] = (failures + [record])[-20:]
        write_json(folder / "quota-state.json", cache)
        return response(cache, now, folder)
