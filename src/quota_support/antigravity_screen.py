"""Parse the quota portion of an Antigravity terminal screen.

Never include screen text in exceptions or return values.
"""
import hashlib
import hmac
import re

from quota_support.errors import QuotaError


_GROUPS = {"GEMINI MODELS": "gemini", "CLAUDE AND GPT MODELS": "claude_gpt"}
_LIMITS = {"Weekly Limit Remaining": "weekly", "Five Hour Limit Remaining": "five_hour"}
_PERCENT = re.compile(r"\[[^\]]*\]\s+([0-9]{1,3}\.[0-9]{2})%")
_REFRESH = re.compile(r"Refreshes in (?:(\d+)d(?: (\d+)h)?(?: (\d+)m)?|(\d+)h(?: (\d+)m)?|(\d+)m)")


def parse_screen(lines, scope_salt):
    if not isinstance(scope_salt, bytes) or len(scope_salt) < 32:
        raise QuotaError("invalid_scope_salt")
    group = None
    limit = None
    groups = {}
    account = None
    for raw in lines:
        line = raw.strip()
        if line.startswith("Account:"):
            value = line[len("Account:"):].strip().lower()
            if account is not None or not re.fullmatch(r"[^@\s\x00-\x1f\x7f]+@[^@\s\x00-\x1f\x7f]+", value) or len(value) > 320:
                raise QuotaError("incompatible_screen", detail="account_format")
            account = hmac.new(scope_salt, b"antigravity-usage-account-v1\0" + value.encode("utf-8"), hashlib.sha256).hexdigest()
        if line in _GROUPS:
            group = _GROUPS[line]
            if group in groups:
                raise QuotaError("incompatible_screen", detail="duplicate_group")
            groups[group] = {}
            limit = None
        elif line in _LIMITS and group:
            limit = _LIMITS[line]
            if limit in groups[group]:
                raise QuotaError("incompatible_screen", detail="duplicate_limit")
            groups[group][limit] = {}
        elif group and limit:
            entry = groups[group][limit]
            if line.startswith("["):
                match = _PERCENT.fullmatch(line)
                if not match or "remaining_percent" in entry or float(match[1]) > 100:
                    raise QuotaError("incompatible_screen", detail="percent_format")
                entry["remaining_percent"] = float(match[1])
            elif line.startswith("Refreshes in") or line == "Quota available":
                if "refresh_minutes" in entry:
                    raise QuotaError("incompatible_screen", detail="duplicate_refresh")
                if line == "Quota available":
                    entry["refresh_minutes"] = None
                else:
                    match = _REFRESH.fullmatch(line)
                    if not match:
                        raise QuotaError("incompatible_screen", detail="refresh_format")
                    d, h1, m1, h2, m2, m3 = (int(x or 0) for x in match.groups())
                    minutes = d * 1440 + (h1 + h2) * 60 + m1 + m2 + m3
                    maximum = 10080 if limit == "weekly" else 300
                    if h1 >= 24 or h2 >= 24 or m1 >= 60 or m2 >= 60 or m3 >= 60 or minutes > maximum:
                        raise QuotaError("incompatible_screen", detail="refresh_range")
                    entry["refresh_minutes"] = minutes
    if account is None:
        raise QuotaError("incompatible_screen", detail="missing_account")
    if "gemini" not in groups:
        raise QuotaError("incompatible_screen", detail="missing_group")
    if set(groups["gemini"]) != {"weekly", "five_hour"}:
        raise QuotaError("incompatible_screen", detail="missing_limit")
    if any(set(entry) != {"remaining_percent", "refresh_minutes"} for entry in groups["gemini"].values()):
        raise QuotaError("incompatible_screen", detail="missing_entry")
    other = groups.get("claude_gpt", {})
    if set(other) != {"weekly", "five_hour"} or any(set(entry) != {"remaining_percent", "refresh_minutes"} for entry in other.values()):
        groups.pop("claude_gpt", None)
    return {"groups": groups, "scope_key": account}
