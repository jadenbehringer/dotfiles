import { View, div } from "gpui-kit";
import { h_flex, v_flex } from "gpui-base";
import { exec, home, theme, window, checking } from "herdr";

const REFRESH_MS = 180000;

function fmtPct(v) {
  if (typeof v !== "number" || Number.isNaN(v)) return "--";
  return `${Math.round(v)}%`;
}

function fmtReset(seconds) {
  if (typeof seconds !== "number" || Number.isNaN(seconds)) return "";
  if (seconds <= 0) return "now";
  const d = Math.floor(seconds / 86400);
  const h = Math.floor((seconds % 86400) / 3600);
  const m = Math.floor((seconds % 3600) / 60);
  if (d > 0) return `${d}d ${h}h`;
  if (h > 0) return `${h}h ${m}m`;
  return `${m}m`;
}

export default class AiUsage extends View {
  data = null;
  error = null;
  loading = false;
  timer = null;

  init() {
    if (checking()) return;
    this.refresh(false);
    this.timer = setInterval(() => {
      if (window()?.visible === false) return;
      this.refresh(false);
    }, REFRESH_MS);
  }

  dispose() {
    if (this.timer) {
      clearInterval(this.timer);
      this.timer = null;
    }
  }

  async refresh(force) {
    if (this.loading) return;
    this.loading = true;
    this.error = null;
    this.notify();
    try {
      const args = force ? ["--refresh", "--compact"] : ["--compact"];
      const res = await exec(`${home()}/.local/bin/ai-usage`, args, { timeout: 25000 });
      if (res.code !== 0) {
        this.error = (res.stderr || res.stdout || `exit ${res.code}`).trim().slice(0, 120);
      } else {
        this.data = JSON.parse(res.stdout);
      }
    } catch (err) {
      this.error = String(err).slice(0, 120);
    } finally {
      this.loading = false;
      this.notify();
    }
  }

  row(t, label, metric, isUsed) {
    if (!metric) return null;
    const val = isUsed ? metric.used_percent : metric.remaining_percent;
    const suffix = isUsed ? "used" : "left";
    const warn = isUsed && typeof val === "number" && val >= 80;
    const reset = fmtReset(metric.resets_in_seconds);
    return h_flex().justify_between().items_center().text_size(11.5)
      .child(div().text_color(t.muted).child(label))
      .child(h_flex().gap(8).items_center()
        .child(div().text_color(warn ? t.blocked : t.foreground).child(`${fmtPct(val)} ${suffix}`))
        .when(Boolean(reset), el => el.child(div().text_color(t.dim).child(reset))));
  }

  laneCard(t, title, lane, rows) {
    return v_flex().gap(4).p(10).rounded(6).border_1().border_color(t.border).bg(t.raised ?? t.chrome)
      .child(h_flex().justify_between().items_center()
        .child(div().font_semibold().text_size(12).text_color(t.foreground).child(title))
        .child(div().text_size(10.5).text_color(lane?.available ? (t.accent ?? t.working) : t.dim)
          .child(lane?.available ? (lane.source === "codex" || lane.stale ? fmtReset(lane.age_seconds) + " old" : lane.manual ? "manual" : lane.cached ? "cached" : "live") : "unavailable")))
      .when(Boolean(lane?.available), el => {
        for (const r of rows) {
          if (r) el = el.child(r);
        }
        return el;
      })
      .when(!lane?.available, el => el.child(div().text_size(11).text_color(t.dim)
        .child(lane?.reason ?? "no data")));
  }

  render() {
    const t = theme();
    const lanes = this.data?.lanes ?? {};
    const claude = lanes.claude;
    const agy = lanes.antigravity;
    const go = lanes.opencode_go;
    const chat = lanes.chatgpt;

    return v_flex().id("ai-usage").size_full().overflow_y_scroll().p(12).gap(10)
      .bg(t.chrome).text_color(t.foreground)
      .child(h_flex().justify_between().items_center()
        .child(div().font_semibold().text_size(13).child("AI Usage"))
        .child(div().id("ai-usage-refresh").px(8).py(3).rounded(4).border_1().border_color(t.border)
          .text_size(11).text_color(this.loading ? t.dim : t.muted)
          .on_click(() => this.refresh(true))
          .child(this.loading ? "Loading..." : "Refresh")))
      .when(Boolean(this.error), el => el.child(div().text_size(11).text_color(t.blocked).child(this.error)))
      .child(this.laneCard(t, lanes.claude2 ? "Claude 1" : "Claude", claude, [
        this.row(t, "5h", claude?.five_hour, true),
        this.row(t, "7d", claude?.seven_day, true),
      ]))
      .when(Boolean(lanes.claude2), el => el.child(this.laneCard(t, "Claude 2", lanes.claude2, [
        this.row(t, "5h", lanes.claude2?.five_hour, true),
        this.row(t, "7d", lanes.claude2?.seven_day, true),
      ])))
      .child(this.laneCard(t, "Antigravity (Gemini)", agy, [
        this.row(t, "5h", agy?.five_hour, false),
        this.row(t, "Weekly", agy?.weekly, false),
      ]))
      .child(this.laneCard(t, "OpenCode Go", go, [
        this.row(t, "5h", go?.rolling_5h, true),
        this.row(t, "Weekly", go?.weekly, true),
        this.row(t, "Monthly", go?.monthly, true),
      ]))
      .child(this.laneCard(t, chat?.source === "codex" ? "Codex" : "ChatGPT", chat, [
        this.row(t, "5h", chat?.five_hour, true),
        this.row(t, "Weekly", chat?.weekly, true),
        this.row(t, "Monthly", chat?.monthly, true),
      ]));
  }
}
