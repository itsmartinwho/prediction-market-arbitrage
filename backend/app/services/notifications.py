"""Alerts when a gap opens: always to the console, to Telegram if configured."""
from __future__ import annotations

import logging
from typing import Any, List, Optional, Protocol

from app.config import Settings
from app.core.price import Quote
from app.core.record import has_catch
from app.core.shapes import buy_label, days_locked

logger = logging.getLogger(__name__)

NAMES = {"polymarket": "Polymarket", "kalshi": "Kalshi"}


def describe(quote: Quote, now: float) -> str:
    """The alert's text: what to buy, where, up to which price, and what for."""
    days = days_locked(quote, now)
    lines = [
        quote.basket.title,
        f"Pay ${quote.cost:,.2f}, get ${quote.back:,.2f} back: ${quote.profit:,.2f} more"
        + ("" if days is None else ", at once" if days == 0 else f", in {days:,.0f} days"),
    ]
    for fill in quote.fills[:12]:
        leg = fill.leg
        lines.append(f"- {NAMES[leg.market.venue]}: {fill.size:,.0f} x {buy_label(leg)} on \"{leg.market.label}\" up to {fill.limit * 100:.1f}c  {leg.event.url}")
    if len(quote.fills) > 12:
        lines.append(f"- and {len(quote.fills) - 12} more")
    if has_catch(quote):
        lines.append(f"The catch: {quote.basket.note or 'the exchanges settle a game that is called off, or decided late, differently.'}")
    return "\n".join(lines)


class Notifier(Protocol):
    async def send(self, text: str) -> bool: ...


class ConsoleNotifier:
    async def send(self, text: str) -> bool:
        print(f"\n{'=' * 60}\n{text}\n{'=' * 60}\n", flush=True)
        return True


class TelegramNotifier:
    """Make a bot with @BotFather for the token; the chat id is your chat with it."""

    def __init__(self, token: str, chat_id: str):
        self.token, self.chat_id = token, chat_id
        self._bot: Optional[Any] = None

    async def send(self, text: str) -> bool:
        try:
            if self._bot is None:
                from aiogram import Bot

                self._bot = Bot(token=self.token)
            await self._bot.send_message(chat_id=self.chat_id, text=text)
            return True
        except Exception as e:
            logger.error("Telegram alert failed: %s", type(e).__name__)
            return False

    async def close(self) -> None:
        if self._bot:
            await self._bot.session.close()


def notifiers(settings: Settings) -> List[Notifier]:
    out: List[Notifier] = [ConsoleNotifier()]
    if settings.telegram_bot_token and settings.telegram_chat_id:
        out.append(TelegramNotifier(settings.telegram_bot_token, settings.telegram_chat_id))
    return out
