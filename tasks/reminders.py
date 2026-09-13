"""
Reminder loop -- pings registered players 1 hour and 15 minutes before a
match's start time. Runs every minute; a match is only ever reminded once per
offset, tracked in matches.reminders_sent.
"""

from __future__ import annotations

import datetime as dt

import discord
from discord.ext import tasks

import config
from core.db import db


def setup(client: discord.Client) -> None:
    @tasks.loop(minutes=1)
    async def _reminder_loop():
        try:
            matches = await db.matches_needing_reminders()
        except Exception:
            return

        now = dt.datetime.now(dt.timezone.utc)
        for match in matches:
            minutes_left = (match.start - now).total_seconds() / 60
            sent = match.sent_reminders
            for offset in sorted(config.REMINDER_OFFSETS_MINUTES, reverse=True):
                if offset in sent:
                    continue
                if minutes_left <= offset:
                    await _send_reminder(client, match, offset, minutes_left)
                    await db.mark_reminder_sent(match.id, offset)

    @_reminder_loop.before_loop
    async def _wait_ready():
        await client.wait_until_ready()

    _reminder_loop.start()
    return _reminder_loop


async def _send_reminder(client: discord.Client, match, offset: int, minutes_left: float) -> None:
    guild = client.get_guild(match.guild_id)
    if guild is None:
        return
    channel = guild.get_channel(match.channel_id)
    if not isinstance(channel, discord.TextChannel):
        return

    from core.db import db as _db
    from views import common

    regs = await _db.registrations(match.id, kept_only=(match.state == "locked"))
    mentions = " ".join(f"<@{r.user_id}>" for r in regs) or f"<@{match.leader_id}>"

    label = "1 hour" if offset == 60 else f"{offset} minutes"
    if minutes_left < 0:
        label = "any moment now"

    embed = common.embed(
        "⏰ Reminder",
        f"**{match.game_type} · {match.region}** starts in **{label}** "
        f"({common.ts(match.start)}).",
        colour=config.EMBED_COLOUR_WARNING,
    )
    try:
        await channel.send(content=mentions, embed=embed)
    except discord.HTTPException:
        pass
