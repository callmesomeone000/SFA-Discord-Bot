"""
The Match Hub panel -- pinned once in #match-hub. Two buttons: Create Match
(opens the wizard) and Help (the handbook). Persistent: survives bot restarts
because its custom_ids never change and it's re-registered on boot.
"""

from __future__ import annotations

import discord

import config
from core import permissions
from core.db import db
from views import common
from views.handbook import handbook_embed


def hub_embed() -> discord.Embed:
    e = common.embed(
        "🎯 Match Hub",
        "Create a match, or check the handbook if you're not sure how something "
        "works.\n\n"
        f"Creating a match needs **{config.MIN_RANK_TO_LEAD}** or above.",
    )
    e.set_footer(text="Strike Force WW3 · Match Bot")
    return e


class HubView(discord.ui.View):
    def __init__(self) -> None:
        super().__init__(timeout=None)

    @discord.ui.button(
        label="Create Match",
        emoji="🗺",
        style=discord.ButtonStyle.primary,
        custom_id="hub:create",
    )
    async def create_match(
        self, interaction: discord.Interaction, button: discord.ui.Button
    ) -> None:
        from views.wizard import start_wizard  # local import: avoid a cycle

        member = interaction.user
        assert isinstance(member, discord.Member)
        try:
            permissions.require_lead(member)
        except permissions.MissingPermission as exc:
            await common.deny(interaction, exc)
            return
        await start_wizard(interaction)

    @discord.ui.button(
        label="Help",
        emoji="📖",
        style=discord.ButtonStyle.secondary,
        custom_id="hub:help",
    )
    async def help_button(
        self, interaction: discord.Interaction, button: discord.ui.Button
    ) -> None:
        await interaction.response.send_message(
            embed=handbook_embed(), ephemeral=True
        )


async def post_hub_panel(channel: discord.TextChannel) -> discord.Message:
    """(Re)posts and pins the Match Hub panel, unpinning any previous one."""
    try:
        pins = await channel.pins()
    except discord.HTTPException:
        pins = []
    for msg in pins:
        if msg.author == channel.guild.me and msg.embeds:
            if msg.embeds[0].title == "🎯 Match Hub":
                try:
                    await msg.unpin()
                except discord.HTTPException:
                    pass

    message = await channel.send(embed=hub_embed(), view=HubView())
    try:
        await message.pin()
    except discord.HTTPException:
        pass
    await db.set_setting("hub_channel_id", str(channel.id))
    await db.set_setting("hub_message_id", str(message.id))
    return message
