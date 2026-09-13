"""
Strike Force WW3 -- Match Bot entrypoint.

UI principle (see docs/SPEC.md): buttons and menus are the primary interface.
Slash commands exist only as a fallback to re-summon panels, never as the
only route to an action.
"""

from __future__ import annotations

import logging

import discord

from discord.ext import commands

import config
from core import permissions
from core.db import db
from tasks import reminders
from views.command_center import build_embed, build_view
from views.handbook import handbook_embed
from views.hub import HubView, post_hub_panel
from views.mapadmin import open_map_admin

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("strikeforce")

intents = discord.Intents.default()
intents.members = True  # required: Server Members intent


class StrikeForceBot(commands.Bot):
    def __init__(self) -> None:
        super().__init__(command_prefix=commands.when_mentioned, intents=intents)

    async def setup_hook(self) -> None:
        await db.connect()

        # Persistent views: the hub panel is a single static view...
        self.add_view(HubView())

        # ...match panels are per-match, so re-attach one per active match,
        # tied to its own pinned message, so restarts don't strand old panels.
        for match in await db.active_matches():
            if match.panel_message_id:
                try:
                    self.add_view(build_view(match), message_id=match.panel_message_id)
                except Exception:
                    log.warning("Could not re-attach view for match %s", match.id)

        reminders.setup(self)

        if config.GUILD_ID:
            guild = discord.Object(id=config.GUILD_ID)
            self.tree.copy_global_to(guild=guild)
            await self.tree.sync(guild=guild)
        else:
            await self.tree.sync()

    async def on_ready(self) -> None:
        log.info("Logged in as %s (%s)", self.user, self.user.id if self.user else "?")


bot = StrikeForceBot()


# --- slash command fallbacks ---------------------------------------------------


@bot.tree.command(description="Re-summon the Command Center panel in this match channel.")
async def commandcenter(interaction: discord.Interaction) -> None:
    match = await db.get_match_by_channel(interaction.channel_id)
    if match is None:
        await interaction.response.send_message(
            "This isn't a match channel.", ephemeral=True
        )
        return
    channel = interaction.channel
    assert isinstance(channel, discord.TextChannel)
    embed = await build_embed(match)
    view = build_view(match)
    message = await channel.send(embed=embed, view=view)
    try:
        await message.pin()
    except discord.HTTPException:
        pass
    bot.add_view(view, message_id=message.id)
    await db.update_match(match.id, panel_message_id=message.id)
    await interaction.response.send_message("Command Center re-posted.", ephemeral=True)


@bot.tree.command(description="Re-post the Match Hub panel in this channel (admin).")
async def matchhub(interaction: discord.Interaction) -> None:
    member = interaction.user
    if not isinstance(member, discord.Member) or not permissions.is_admin(member):
        await interaction.response.send_message(
            "Admins only.", ephemeral=True
        )
        return
    channel = interaction.channel
    assert isinstance(channel, discord.TextChannel)
    await post_hub_panel(channel)
    await interaction.response.send_message("Match Hub posted.", ephemeral=True)


@bot.tree.command(description="Show the match bot handbook.")
async def handbook(interaction: discord.Interaction) -> None:
    await interaction.response.send_message(embed=handbook_embed(), ephemeral=True)


@bot.tree.command(description="Open the map data editor (map editors only).")
async def mapeditor(interaction: discord.Interaction) -> None:
    await open_map_admin(interaction)


if __name__ == "__main__":
    if not config.TOKEN:
        raise SystemExit(
            "DISCORD_TOKEN is not set. Copy .env.example to .env and paste your bot token."
        )
    bot.run(config.TOKEN)
