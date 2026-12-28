"""Optional webhook notifications (Telegram / Discord / GitHub Issue summary)."""

from __future__ import annotations

import json
import os
import urllib.request
from typing import Any

from .models import SignalResult


def format_signal_message(signal: SignalResult) -> str:
    """Format a compact plain-text signal alert."""
    tp = signal.trade_plan
    stale_tag = " [STALE DATA]" if signal.is_stale else ""
    macro_tag = " (macro: delayed Yahoo)" if signal.macro_source == "yahoo_delayed" else ""
    lines = [
        f"Gold ({signal.broker_symbol} {signal.timeframe} via {signal.source.upper()}){stale_tag}: {signal.action} (Grade {signal.grade})",
        f"Closed Bar Price: ${signal.price:.2f} | Score: {signal.raw_score:+.3f} | Conf: {signal.confidence * 100:.0f}%{macro_tag}",
        f"Regime: {signal.regime.regime} | Session: {signal.session}",
    ]
    if signal.is_stale and signal.stale_reason:
        lines.insert(0, signal.stale_reason)
    if signal.ml_prob_up is not None:
        lines.append(f"ML P(up): {signal.ml_prob_up * 100:.1f}%")
    if tp.entry is not None:
        lines.append(
            f"Plan: Entry ${tp.entry:.2f} | SL ${tp.stop_loss:.2f} | TP1 ${tp.take_profit_1:.2f} | TP2 ${tp.take_profit_2:.2f}"
        )
    if signal.reasons:
        lines.append("Drivers: " + " | ".join(signal.reasons[:3]))
    lines.append("Note: Educational/research signal only, not financial advice.")
    return "\n".join(lines)


def _post_json(url: str, payload: dict[str, Any], timeout: int = 10) -> None:
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=data,
        headers={"Content-Type": "application/json", "User-Agent": "gold-signal-engine/0.1"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=timeout):
        pass


def send_notifications(signal: SignalResult, only_actionable: bool = False) -> list[str]:
    """Send optional Telegram/Discord notifications based on env vars. Never logs secret values."""
    if only_actionable and signal.action == "NEUTRAL":
        return ["skipped_neutral"]

    sent: list[str] = []
    text = format_signal_message(signal)

    tg_token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    tg_chat = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
    if tg_token and tg_chat:
        url = f"https://api.telegram.org/bot{tg_token}/sendMessage"
        _post_json(url, {"chat_id": tg_chat, "text": text})
        sent.append("telegram")

    discord_url = os.environ.get("DISCORD_WEBHOOK_URL", "").strip()
    if discord_url:
        _post_json(discord_url, {"content": text})
        sent.append("discord")

    return sent
