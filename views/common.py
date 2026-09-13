"""Shared embed styling and small UI helpers."""

from __future__ import annotations

import datetime as dt

import discord

import config
from core.permissions import MissingPermission


def embed(
    title: str,
    description: str = "",
    *,
    colour: int = config.EMBED_COLOUR_PRIMARY,
) -> discord.Embed:
    return discord.Embed(
        title=title, description=description or discord.utils.MISSING, colour=colour
    )


def breadcrumb(steps: list[str], current: str) -> str:
    """'Game Type → **[Region]** → Timezone → Time → Confirm'"""
    parts = []
    for step in steps:
        parts.append(f"**[{step}]**" if step == current else step)
    return " → ".join(parts)


def ts(moment: dt.datetime, style: str = "F") -> str:
    """
    Discord timestamp markup.

    Renders in each viewer's own local time, which matters for an alliance
    spread across timezones -- nobody has to do the conversion in their head.
    """
    return f"<t:{int(moment.timestamp())}:{style}>"


def fmt_score(value: float | None) -> str:
    """13.0 -> '13', 12.5 -> '12.5'."""
    if value is None:
        return "-"
    return f"{value:g}"


async def deny(interaction: discord.Interaction, exc: MissingPermission) -> None:
    await reply(interaction, embed(
        "⛔ Not allowed", exc.message, colour=config.EMBED_COLOUR_DANGER
    ))


async def reply(
    interaction: discord.Interaction,
    payload: discord.Embed,
    *,
    view: discord.ui.View | None = None,
    ephemeral: bool = True,
) -> None:
    """Send-or-edit, so a handler doesn't care whether it already responded."""
    kwargs: dict = {"embed": payload, "ephemeral": ephemeral}
    if view is not None:
        kwargs["view"] = view
    if interaction.response.is_done():
        kwargs.pop("ephemeral", None)
        await interaction.followup.send(**kwargs, ephemeral=ephemeral)
    else:
        await interaction.response.send_message(**kwargs)


async def edit(
    interaction: discord.Interaction,
    payload: discord.Embed,
    view: discord.ui.View | None = None,
) -> None:
    """Replace the ephemeral message in place -- how the wizard advances."""
    if interaction.response.is_done():
        await interaction.edit_original_response(embed=payload, view=view)
    else:
        await interaction.response.edit_message(embed=payload, view=view)


def chunk(items: list[str], limit: int = 1024) -> list[str]:
    """
    Split a list of rendered lines into embed-field-sized blocks.

    Embed fields cap at 1024 characters. A 12-player kill board or a 60-country
    list will blow past that, and Discord rejects the whole message rather than
    truncating, so callers must split before sending.
    """
    blocks: list[str] = []
    current = ""
    for item in items:
        candidate = f"{current}\n{item}" if current else item
        if len(candidate) > limit:
            if current:
                blocks.append(current)
            current = item
        else:
            current = candidate
    if current:
        blocks.append(current)
    return blocks


def add_long_field(
    target: discord.Embed, name: str, lines: list[str], *, inline: bool = False
) -> None:
    """Add a field, spilling into '(cont.)' fields when it's too long."""
    blocks = chunk(lines)
    if not blocks:
        return
    for index, block in enumerate(blocks):
        target.add_field(
            name=name if index == 0 else f"{name} (cont.)",
            value=block,
            inline=inline,
        )
