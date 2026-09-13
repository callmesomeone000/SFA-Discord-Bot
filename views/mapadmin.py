"""
Admin map editor -- add or edit game types, regions and countries without a
code change or redeploy. Gated to config.MAP_EDITOR_ROLES.
"""

from __future__ import annotations

import discord

from core import permissions
from core.mapdata import maps, parse_bulk_countries
from views import common


async def open_map_admin(interaction: discord.Interaction) -> None:
    try:
        permissions.require_map_editor(interaction.user)  # type: ignore[arg-type]
    except permissions.MissingPermission as exc:
        await common.deny(interaction, exc)
        return
    embed, view = _root()
    await interaction.response.send_message(embed=embed, view=view, ephemeral=True)


def _root():
    summary = maps.summary()
    e = common.embed(
        "🗺 Map Editor",
        f"{summary['game_types']} game types · {summary['populated']} populated · "
        f"{summary['regions']} regions · {summary['countries']} countries",
    )
    if summary["empty"]:
        common.add_long_field(e, "Empty (hidden from Create Match)", summary["empty"])

    view = discord.ui.View(timeout=300)
    new_btn = discord.ui.Button(label="➕ New Game Type", style=discord.ButtonStyle.success)

    async def new_cb(interaction: discord.Interaction) -> None:
        await interaction.response.send_modal(_NewGameTypeModal())

    new_btn.callback = new_cb
    view.add_item(new_btn)

    types = maps.all_game_types()
    if types:
        select = discord.ui.Select(
            placeholder="Edit a game type…",
            options=[discord.SelectOption(label=gt.name) for gt in types[:25]],
        )

        async def select_cb(interaction: discord.Interaction) -> None:
            embed, gview = _game_type_view(select.values[0])
            await common.edit(interaction, embed, gview)

        select.callback = select_cb
        view.add_item(select)
    return e, view


class _NewGameTypeModal(discord.ui.Modal, title="New Game Type"):
    name = discord.ui.TextInput(label="Name", max_length=100)
    speed = discord.ui.TextInput(
        label="Speed (1X / 4X / 8X, blank if none)", required=False, max_length=8
    )
    max_players = discord.ui.TextInput(
        label="Squad cap (blank = default 5)", required=False, max_length=3
    )

    async def on_submit(self, interaction: discord.Interaction) -> None:
        name = str(self.name.value).strip()
        speed = str(self.speed.value).strip() or None
        cap = None
        if str(self.max_players.value).strip():
            try:
                cap = int(str(self.max_players.value).strip())
            except ValueError:
                await interaction.response.send_message(
                    "Squad cap must be a number.", ephemeral=True
                )
                return
        ok = maps.add_game_type(name, speed=speed, max_players=cap)
        if not ok:
            await interaction.response.send_message(
                f"**{name}** already exists.", ephemeral=True
            )
            return
        embed, view = _game_type_view(name)
        await interaction.response.send_message(embed=embed, view=view, ephemeral=True)


def _game_type_view(name: str):
    gt = maps.game_type(name)
    e = common.embed(f"🗺 {name}")
    if gt is None:
        e.description = "This game type no longer exists."
        return e, discord.ui.View()

    e.add_field(name="Speed", value=gt.speed or "—", inline=True)
    e.add_field(name="Modes", value=", ".join(gt.modes), inline=True)
    e.add_field(name="Squad cap", value=str(gt.max_players), inline=True)
    if gt.regions:
        lines = [f"**{r}** — {len(cs)} countries" for r, cs in sorted(gt.regions.items())]
        common.add_long_field(e, "Regions", lines)
    else:
        e.add_field(name="Regions", value="None yet — add one below.", inline=False)

    view = discord.ui.View(timeout=300)

    add_region_btn = discord.ui.Button(label="➕ Add Region", style=discord.ButtonStyle.success)

    async def add_region_cb(interaction: discord.Interaction) -> None:
        await interaction.response.send_modal(_NewRegionModal(name))

    add_region_btn.callback = add_region_cb
    view.add_item(add_region_btn)

    if gt.regions:
        select = discord.ui.Select(
            placeholder="Edit countries in a region…",
            options=[discord.SelectOption(label=r) for r in sorted(gt.regions)[:25]],
        )

        async def region_cb(interaction: discord.Interaction) -> None:
            embed, rview = _region_view(name, select.values[0])
            await common.edit(interaction, embed, rview)

        select.callback = region_cb
        view.add_item(select)

    back_btn = discord.ui.Button(label="◀ Back", style=discord.ButtonStyle.secondary)

    async def back_cb(interaction: discord.Interaction) -> None:
        embed, rview = _root()
        await common.edit(interaction, embed, rview)

    back_btn.callback = back_cb
    view.add_item(back_btn)
    return e, view


class _NewRegionModal(discord.ui.Modal, title="New Region"):
    region = discord.ui.TextInput(label="Region name", max_length=100)

    def __init__(self, game_type: str):
        super().__init__()
        self.game_type = game_type

    async def on_submit(self, interaction: discord.Interaction) -> None:
        ok = maps.add_region(self.game_type, str(self.region.value).strip())
        if not ok:
            await interaction.response.send_message(
                "That region already exists (or the game type is gone).", ephemeral=True
            )
            return
        embed, view = _game_type_view(self.game_type)
        await interaction.response.send_message(embed=embed, view=view, ephemeral=True)


def _region_view(game_type: str, region: str):
    gt = maps.game_type(game_type)
    e = common.embed(f"🌍 {game_type} · {region}")
    countries = gt.countries(region) if gt else []
    if countries:
        common.add_long_field(
            e, f"Countries ({len(countries)})", [c.inline() for c in countries]
        )
    else:
        e.add_field(name="Countries", value="None yet.", inline=False)

    view = discord.ui.View(timeout=300)
    bulk_btn = discord.ui.Button(label="📋 Bulk Paste", style=discord.ButtonStyle.success)

    async def bulk_cb(interaction: discord.Interaction) -> None:
        await interaction.response.send_modal(_BulkImportModal(game_type, region))

    bulk_btn.callback = bulk_cb
    view.add_item(bulk_btn)

    single_btn = discord.ui.Button(label="➕ Add One Country", style=discord.ButtonStyle.secondary)

    async def single_cb(interaction: discord.Interaction) -> None:
        await interaction.response.send_modal(_SingleCountryModal(game_type, region))

    single_btn.callback = single_cb
    view.add_item(single_btn)

    back_btn = discord.ui.Button(label="◀ Back", style=discord.ButtonStyle.secondary)

    async def back_cb(interaction: discord.Interaction) -> None:
        embed, gview = _game_type_view(game_type)
        await common.edit(interaction, embed, gview)

    back_btn.callback = back_cb
    view.add_item(back_btn)
    return e, view


class _SingleCountryModal(discord.ui.Modal, title="Add / Update Country"):
    name = discord.ui.TextInput(label="Country name", max_length=100)
    doctrine = discord.ui.TextInput(
        label="Doctrine (Eastern / European / Western, or blank)", required=False, max_length=20
    )
    cities = discord.ui.TextInput(label="Cities", max_length=5)

    def __init__(self, game_type: str, region: str):
        super().__init__()
        self.game_type, self.region = game_type, region

    async def on_submit(self, interaction: discord.Interaction) -> None:
        try:
            cities = int(str(self.cities.value).strip())
        except ValueError:
            await interaction.response.send_message("Cities must be a number.", ephemeral=True)
            return
        maps.upsert_country(
            self.game_type, self.region, str(self.name.value).strip(),
            str(self.doctrine.value).strip().title(), cities,
        )
        embed, view = _region_view(self.game_type, self.region)
        await interaction.response.send_message(embed=embed, view=view, ephemeral=True)


class _BulkImportModal(discord.ui.Modal, title="Bulk Import Countries"):
    text = discord.ui.TextInput(
        label="One per line: Name, Doctrine, Cities",
        style=discord.TextStyle.paragraph,
        max_length=4000,
    )

    def __init__(self, game_type: str, region: str):
        super().__init__()
        self.game_type, self.region = game_type, region

    async def on_submit(self, interaction: discord.Interaction) -> None:
        rows, errors = parse_bulk_countries(str(self.text.value))
        written = maps.bulk_import(self.game_type, self.region, rows)
        embed, view = _region_view(self.game_type, self.region)
        embed.add_field(name="Result", value=f"{written} row(s) written.", inline=False)
        if errors:
            common.add_long_field(embed, "⚠ Errors", errors)
        await interaction.response.send_message(embed=embed, view=view, ephemeral=True)
