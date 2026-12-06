using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Drawing.Text;
using System.Globalization;
using System.IO;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Security.Cryptography;
using System.Text;
using System.Threading;
using System.Threading.Tasks;
using System.Web.Script.Serialization;
using System.Windows.Forms;

internal sealed partial class UsageToggleForm
{
    private static BackendReply ReadUiReply(Dictionary<string, object> data)
    {
        try
        {
            BackendReply reply = new BackendReply();
            reply.Ok = RequireBoolean(data, "ok");
            reply.Enabled = RequireBoolean(data, "enabled");
            reply.CanEnable = RequireBoolean(data, "can_enable");
            reply.Title = RequireString(data, "title");
            reply.Detail = RequireString(data, "detail");
            reply.ExpiresLabel = RequireString(data, "expires_label");
            object tooltip;
            reply.Tooltip = data.TryGetValue("tooltip", out tooltip) && tooltip is string ? (string)tooltip : "";
            return reply;
        }
        catch (FormatException) { throw new InvalidOperationException("設定の応答を読み取れませんでした。"); }
    }

    private static MonitorReply ReadMonitorReply(Dictionary<string, object> data)
    {
        try
        {
            MonitorReply reply = new MonitorReply();
            reply.Ok = RequireBoolean(data, "ok");
            reply.Mismatch = RequireBoolean(data, "mismatch");
            reply.Alert = RequireBoolean(data, "alert");
            reply.Title = RequireString(data, "title");
            reply.Detail = RequireString(data, "detail");
            reply.CheckedLabel = RequireString(data, "checked_label");
            reply.BaselineLabel = RequireString(data, "baseline_label");
            reply.CurrentLabel = RequireString(data, "current_label");
            reply.Signature = RequireString(data, "signature");
            object selection;
            reply.NeedsClientSelection = data.TryGetValue("needs_client_selection", out selection) && selection is bool && (bool)selection;
            object stopped;
            reply.PolicyStopped = data.TryGetValue("policy_stopped", out stopped) && stopped is bool && (bool)stopped;
            return reply;
        }
        catch (FormatException) { throw new InvalidOperationException("バージョンの応答を読み取れませんでした。"); }
    }

    private static UsageReply ReadUsageReply(Dictionary<string, object> data)
    {
        try
        {
            UsageReply reply = new UsageReply();
            reply.Ok = RequireBoolean(data, "ok");
            reply.Stale = RequireBoolean(data, "stale");
            reply.Title = RequireString(data, "title");
            reply.Detail = RequireString(data, "detail");
            reply.Note = RequireString(data, "note");
            reply.CheckedLabel = RequireString(data, "checked_label");
            reply.Tooltip = RequireString(data, "tooltip");
            object scope;
            reply.Scope = data.TryGetValue("scope", out scope) && scope is string ? (string)scope : "";
            object blocked;
            if (data.TryGetValue("blocked", out blocked))
            {
                if (!(blocked is bool)) throw new FormatException();
                reply.Blocked = (bool)blocked;
            }
            object reset;
            if (data.TryGetValue("next_reset_at", out reset) && (reset is int || reset is long || reset is double || reset is decimal))
            {
                double value = Convert.ToDouble(reset, CultureInfo.InvariantCulture);
                if (!Double.IsNaN(value) && !Double.IsInfinity(value)) reply.NextResetAt = value;
            }
            reply.Forecast = ReadForecastReply(data);
            reply.Credit = ReadCreditReply(data);
            object remaining;
            if (!data.TryGetValue("remaining_percent", out remaining)) throw new FormatException();
            if (remaining != null)
            {
                if (!(remaining is int) && !(remaining is long) && !(remaining is double) && !(remaining is decimal))
                    throw new FormatException();
                double percent = Convert.ToDouble(remaining, CultureInfo.InvariantCulture);
                if (Double.IsNaN(percent) || Double.IsInfinity(percent) || percent < 0 || percent > 100)
                    throw new FormatException();
                reply.RemainingPercent = percent;
            }
            return reply;
        }
        catch (FormatException) { throw new InvalidOperationException("使用枠の応答を読み取れませんでした。"); }
    }

    private static CreditReply ReadCreditReply(Dictionary<string, object> data)
    {
        object raw;
        if (!data.TryGetValue("credit", out raw) || raw == null) return null;
        var credit = raw as Dictionary<string, object>;
        if (credit == null) throw new FormatException();
        string kind = RequireString(credit, "kind");
        string text = RequireString(credit, "tray_text");
        if ((kind != "codex_credits" && kind != "claude_extra_usage")
            || text == null || !System.Text.RegularExpressions.Regex.IsMatch(text, @"\A(?:[0-9]{1,3}|[1-9][0-9]?[kMG]|\.[1-9][MG]|\u221e|\u00a4)\z")) throw new FormatException();
        foreach (char c in text) if (Char.IsControl(c) || Char.IsSurrogate(c)) throw new FormatException();
        return new CreditReply { Kind = kind, TrayText = text,
            AmountKnown = RequireBoolean(credit, "amount_known"),
            Title = RequireString(credit, "title"), Summary = RequireString(credit, "summary") };
    }

    private static ForecastReply ReadForecastReply(Dictionary<string, object> data)
    {
        ForecastReply collecting = new ForecastReply {
            Status = "collecting", Title = "準備中",
            Detail = "まだ予測を判定できません。残量の更新時に再確認します。"
        };
        object raw;
        if (!data.TryGetValue("forecast", out raw) || !(raw is Dictionary<string, object>)) return collecting;
        try
        {
            Dictionary<string, object> forecast = (Dictionary<string, object>)raw;
            string status = RequireString(forecast, "status");
            if (status != "comfortable" && status != "tight" && status != "at_risk"
                && status != "collecting" && status != "unavailable") throw new FormatException();
            string title = RequireString(forecast, "title");
            string detail = RequireString(forecast, "detail");
            if (String.IsNullOrWhiteSpace(title) || title.Length > 200 || detail.Length > 4000) throw new FormatException();
            object window;
            if (!forecast.TryGetValue("window_label", out window) || (window != null && !(window is string))) throw new FormatException();
            CheckForecastNumber(forecast, "observed_hours", Double.MaxValue);
            CheckForecastNumber(forecast, "projected_remaining_percent", 100);
            return new ForecastReply { Status = status, Title = title, Detail = detail };
        }
        catch (FormatException) { return collecting; }
    }

    private static void CheckForecastNumber(Dictionary<string, object> data, string name, double maximum)
    {
        object value;
        if (!data.TryGetValue(name, out value)) throw new FormatException();
        if (value == null) return;
        if (!(value is int) && !(value is long) && !(value is double) && !(value is decimal)) throw new FormatException();
        double number = Convert.ToDouble(value, CultureInfo.InvariantCulture);
        if (Double.IsNaN(number) || Double.IsInfinity(number) || number < 0 || number > maximum) throw new FormatException();
    }

    private static ReviewReply ReadReviewReply(Dictionary<string, object> data)
    {
        try
        {
            ReviewReply reply = new ReviewReply();
            reply.Ok = RequireBoolean(data, "ok");
            reply.ShouldPrompt = RequireBoolean(data, "should_prompt");
            reply.CanReview = RequireBoolean(data, "can_review");
            reply.Title = RequireString(data, "title");
            reply.Detail = RequireString(data, "detail");
            reply.Signature = RequireString(data, "signature");
            reply.RequestPath = RequireString(data, "request_path");
            return reply;
        }
        catch (FormatException) { throw new InvalidOperationException("AIレビュー設定の応答を読み取れませんでした。"); }
    }

    private static bool RequireBoolean(Dictionary<string, object> data, string key)
    {
        object value;
        if (!data.TryGetValue(key, out value) || !(value is bool)) throw new FormatException();
        return (bool)value;
    }

    private static string RequireString(Dictionary<string, object> data, string key)
    {
        object value;
        if (!data.TryGetValue(key, out value) || !(value is string)) throw new FormatException();
        return (string)value;
    }

    private sealed class BackendReply
    {
        public bool Ok;
        public bool Enabled;
        public bool CanEnable;
        public string Title;
        public string Detail;
        public string ExpiresLabel;
        public string Tooltip;
    }

    private sealed class MonitorReply
    {
        public bool Ok;
        public bool Mismatch;
        public bool Alert;
        public string Title;
        public string Detail;
        public string CheckedLabel;
        public string BaselineLabel;
        public string CurrentLabel;
        public string Signature;
        public bool NeedsClientSelection;
        public bool PolicyStopped;
    }

    private sealed class UsageReply
    {
        public bool Ok;
        public bool Stale;
        public bool Blocked;
        public ForecastReply Forecast;
        public CreditReply Credit;
        public string Title;
        public string Detail;
        public string Note;
        public string CheckedLabel;
        public string Tooltip;
        public string Scope;
        public double? RemainingPercent;
        public double? NextResetAt;
    }

    private sealed class CreditReply
    {
        public string Kind;
        public string TrayText;
        public bool AmountKnown;
        public string Title;
        public string Summary;
    }

    private sealed class ForecastReply
    {
        public string Status;
        public string Title;
        public string Detail;
    }

    private sealed class ReviewReply
    {
        public bool Ok;
        public bool ShouldPrompt;
        public bool CanReview;
        public string Title;
        public string Detail;
        public string Signature;
        public string RequestPath;
    }

}
