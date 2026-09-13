"""
Channel and category management.

Everything here is plain Discord plumbing: creating the match channel, setting
who can see it at each stage, moving it between categories, and rolling the
archive categories over when they fill up. No game data touches this file.
"""

from __future__ import annotations

import re
import unicodedata

import discord

import config
from core import permissions

_ROMAN_MAP = [
    (1000, "M"), (900, "CM"), (500, "D"), (400, "CD"),
    (100, "C"), (90, "XC"), (50, "L"), (40, "XL"),
    (10, "X"), (9, "IX"), (5, "V"), (4, "IV"), (1, "I"),
]


def int_to_roman(n: int) -> str:
    out = []
    for value, symbol in _ROMAN_MAP:
        while n >= value:
            out.append(symbol)
            n -= value
    return "".join(out)


def roman_to_int(s: str) -> int:
    values = {"I": 1, "V": 5, "X": 10, "L": 50, "C": 100, "D": 500, "M": 1000}
    total = 0
    prev = 0
    for ch in reversed(s.upper()):
        val = values.get(ch, 0)
        if val < prev:
            total -= val
        else:
            total += val
            prev = val
    return total


def slugify(text: str) -> str:
    """Discord channel-name-safe slug: lowercase, hyphens, no junk."""
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    text = text.lower().strip()
    text = re.sub(r"[^a-z0-9]+", "-", text)
    text = re.sub(r"-+", "-", text).strip("-")
    return text or "match"


# --- categories --------------------------------------------------------------


async def get_or_create_category(
    guild: discord.Guild, name: str
) -> discord.CategoryChannel:
    existing = permissions.find_category(guild, name)
    if existing:
        return existing
    return await guild.create_category(name, reason="Strike Force bot: category setup")


def _find_numbered_categories(
    guild: discord.Guild, prefix: str
) -> list[tuple[int, discord.CategoryChannel]]:
    pattern = re.compile(rf"^{re.escape(prefix)}\s+([IVXLCDM]+)$", re.IGNORECASE)
    out = []
    for cat in guild.categories:
        m = pattern.match(cat.name.strip())
        if m:
            out.append((roman_to_int(m.group(1)), cat))
    out.sort(key=lambda x: x[0])
    return out


async def get_rollover_category(
    guild: discord.Guild, prefix: str
) -> discord.CategoryChannel:
    """
    The current archive category for `prefix` (e.g. "Victory Wall"), creating
    the first or the next-numbered one as needed.

    Rolls over at config.CATEGORY_CHANNEL_CAP so a match never fails to
    archive because the wall filled up mid-move.
    """
    numbered = _find_numbered_categories(guild, prefix)
    if not numbered:
        return await guild.create_category(
            f"{prefix} {int_to_roman(1)}", reason="Strike Force bot: archive rollover"
        )
    highest_num, highest_cat = numbered[-1]
    if len(highest_cat.channels) >= config.CATEGORY_CHANNEL_CAP:
        return await guild.create_category(
            f"{prefix} {int_to_roman(highest_num + 1)}",
            reason="Strike Force bot: archive rollover",
        )
    return highest_cat


async def get_live_category(
    guild: discord.Guild, speed: str | None
) -> discord.CategoryChannel:
    name = (
        config.LIVE_CATEGORY_TEMPLATE.format(speed=speed)
        if speed
        else config.LIVE_CATEGORY_FALLBACK
    )
    return await get_or_create_category(guild, name)


# --- match channel permissions ------------------------------------------------


def _base_overwrites(
    guild: discord.Guild, *, view_roles: list[discord.Role]
) -> dict:
    overwrites = {
        guild.default_role: discord.PermissionOverwrite(view_channel=False),
    }
    for role in view_roles:
        overwrites[role] = discord.PermissionOverwrite(
            view_channel=True, send_messages=True, read_message_history=True
        )
    for role in permissions.admin_roles(guild):
        overwrites[role] = discord.PermissionOverwrite(
            view_channel=True,
            send_messages=True,
            read_message_history=True,
            manage_messages=True,
        )
    return overwrites


async def create_match_channel(
    guild: discord.Guild,
    *,
    game_type: str,
    region: str,
    leader: discord.Member,
) -> discord.TextChannel:
    category = await get_or_create_category(guild, config.PREGAME_CATEGORY)
    overwrites = _base_overwrites(guild, view_roles=permissions.verified_roles(guild))
    overwrites[leader] = discord.PermissionOverwrite(
        view_channel=True,
        send_messages=True,
        read_message_history=True,
        manage_messages=True,
    )
    name = f"{slugify(game_type)}-{slugify(region)}-{slugify(leader.display_name)}"
    return await guild.create_text_channel(
        name=name,
        category=category,
        overwrites=overwrites,
        reason=f"Match created by {leader}",
    )


async def lock_channel(
    channel: discord.TextChannel,
    guild: discord.Guild,
    *,
    leader: discord.Member | None,
    kept_ids: set[int],
) -> None:
    """Narrow the channel to kept players + admins only."""
    overwrites = {
        guild.default_role: discord.PermissionOverwrite(view_channel=False),
    }
    for role in permissions.verified_roles(guild):
        overwrites[role] = discord.PermissionOverwrite(view_channel=False)
    for role in permissions.admin_roles(guild):
        overwrites[role] = discord.PermissionOverwrite(
            view_channel=True,
            send_messages=True,
            read_message_history=True,
            manage_messages=True,
        )
    if leader is not None:
        overwrites[leader] = discord.PermissionOverwrite(
            view_channel=True,
            send_messages=True,
            read_message_history=True,
            manage_messages=True,
        )
    for user_id in kept_ids:
        member = guild.get_member(user_id)
        if member is not None:
            overwrites[member] = discord.PermissionOverwrite(
                view_channel=True, send_messages=True, read_message_history=True
            )
    await channel.edit(overwrites=overwrites, reason="Roster locked")


async def move_to_live(
    channel: discord.TextChannel, guild: discord.Guild, *, speed: str | None
) -> None:
    category = await get_live_category(guild, speed)
    await channel.edit(category=category, sync_permissions=False, reason="Game started")


async def rename_channel(channel: discord.TextChannel, new_name: str) -> None:
    await channel.edit(name=new_name, reason="Match renamed")


async def archive_channel(
    channel: discord.TextChannel, guild: discord.Guild, *, won: bool
) -> discord.CategoryChannel:
    prefix = config.VICTORY_CATEGORY_PREFIX if won else config.LOSS_CATEGORY_PREFIX
    category = await get_rollover_category(guild, prefix)
    overwrites = dict(channel.overwrites)
    for role in permissions.verified_roles(guild):
        overwrites[role] = discord.PermissionOverwrite(view_channel=False)
    await channel.edit(
        category=category,
        overwrites=overwrites,
        sync_permissions=False,
        reason="Match archived",
    )
    return category
