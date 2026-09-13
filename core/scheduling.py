"""
Discord scheduled events + timezone-offset handling for the Create Match
wizard.

We don't know a member's real IANA timezone (Discord doesn't expose it), so
"Timezone" in the wizard is a fixed UTC offset the leader picks for
themselves. Match times are stored in the DB as UTC; everything shown to
players uses Discord's own <t:...> timestamp markup, which renders in each
viewer's local time automatically.
"""

from __future__ import annotations

import datetime as dt

import discord

# Offsets a human would actually pick, half-hour granularity included where it
# matters (e.g. India, parts of Australia).
UTC_OFFSETS: list[str] = [
    "UTC-12", "UTC-11", "UTC-10", "UTC-9", "UTC-8", "UTC-7", "UTC-6", "UTC-5",
    "UTC-4", "UTC-3:30", "UTC-3", "UTC-2", "UTC-1", "UTC+0", "UTC+1", "UTC+2",
    "UTC+3", "UTC+3:30", "UTC+4", "UTC+4:30", "UTC+5", "UTC+5:30", "UTC+5:45",
    "UTC+6", "UTC+6:30", "UTC+7", "UTC+8", "UTC+9", "UTC+9:30", "UTC+10",
    "UTC+10:30", "UTC+11", "UTC+12", "UTC+13", "UTC+14",
]


def parse_offset(tz_name: str) -> dt.timezone:
    """'UTC+5:30' -> timezone(timedelta(hours=5, minutes=30))"""
    body = tz_name.replace("UTC", "").strip()
    if not body or body == "+0":
        return dt.timezone.utc
    sign = -1 if body.startswith("-") else 1
    body = body.lstrip("+-")
    if ":" in body:
        hours_s, minutes_s = body.split(":")
    else:
        hours_s, minutes_s = body, "0"
    delta = dt.timedelta(hours=int(hours_s), minutes=int(minutes_s)) * sign
    return dt.timezone(delta, name=tz_name)


def local_to_utc(
    year: int, month: int, day: int, hour: int, minute: int, tz_name: str
) -> dt.datetime:
    tz = parse_offset(tz_name)
    local = dt.datetime(year, month, day, hour, minute, tzinfo=tz)
    return local.astimezone(dt.timezone.utc)


def upcoming_dates(days: int = 14) -> list[dt.date]:
    today = dt.datetime.now(dt.timezone.utc).date()
    return [today + dt.timedelta(days=i) for i in range(days)]


async def create_scheduled_event(
    guild: discord.Guild,
    *,
    name: str,
    start: dt.datetime,
    end: dt.datetime,
    description: str,
    channel: discord.TextChannel,
) -> discord.ScheduledEvent | None:
    try:
        return await guild.create_scheduled_event(
            name=name[:100],
            description=description[:1000],
            start_time=start,
            end_time=end,
            entity_type=discord.EntityType.external,
            location=channel.name,
            privacy_level=discord.PrivacyLevel.guild_only,
        )
    except discord.HTTPException:
        return None


async def update_scheduled_event(
    guild: discord.Guild,
    event_id: int | None,
    *,
    start: dt.datetime,
    end: dt.datetime,
) -> None:
    if not event_id:
        return
    try:
        event = guild.get_scheduled_event(event_id) or await guild.fetch_scheduled_event(
            event_id
        )
        await event.edit(start_time=start, end_time=end)
    except discord.HTTPException:
        pass


async def delete_scheduled_event(guild: discord.Guild, event_id: int | None) -> None:
    if not event_id:
        return
    try:
        event = guild.get_scheduled_event(event_id) or await guild.fetch_scheduled_event(
            event_id
        )
        await event.delete()
    except discord.HTTPException:
        pass
