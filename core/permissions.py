"""
Rank and permission helpers.

Roles are matched by name, case-insensitively, so leadership can rename a rank
in Discord without a code change. If a rank is renamed to something not in
config.RANKS it stops counting as a rank -- which fails closed (member loses
access) rather than open.
"""

from __future__ import annotations

import discord

import config


def member_rank_level(member: discord.Member) -> int:
    """Highest rank level the member holds, or -1 if they hold none."""
    return max(
        (config.rank_level(role.name) for role in member.roles),
        default=-1,
    )


def member_rank_name(member: discord.Member) -> str | None:
    """The member's highest rank, by name. Used on field reports."""
    best_level, best_name = -1, None
    for role in member.roles:
        level = config.rank_level(role.name)
        if level > best_level:
            best_level, best_name = level, role.name
    return best_name


def member_rank_role(member: discord.Member) -> discord.Role | None:
    best_level, best_role = -1, None
    for role in member.roles:
        level = config.rank_level(role.name)
        if level > best_level:
            best_level, best_role = level, role
    return best_role


def is_admin(member: discord.Member) -> bool:
    if member.guild_permissions.administrator:
        return True
    admin_names = {name.lower() for name in config.ADMIN_ROLES}
    return any(role.name.lower() in admin_names for role in member.roles)


def can_edit_maps(member: discord.Member) -> bool:
    if member.guild_permissions.administrator:
        return True
    editor_names = {name.lower() for name in config.MAP_EDITOR_ROLES}
    return any(role.name.lower() in editor_names for role in member.roles)


def can_lead(member: discord.Member) -> bool:
    """Corporal and above may create a match."""
    if is_admin(member):
        return True
    return member_rank_level(member) >= config.rank_level(config.MIN_RANK_TO_LEAD)


def is_verified(member: discord.Member) -> bool:
    """Recruit and above. Unverified members can't see match channels."""
    if is_admin(member):
        return True
    return member_rank_level(member) >= config.rank_level(config.MIN_RANK_VERIFIED)


def controls_match(member: discord.Member, leader_id: int) -> bool:
    """Leader-or-admin gate for Lock Roster, Start/End Game, Cancel, etc."""
    return member.id == leader_id or is_admin(member)


def verified_roles(guild: discord.Guild) -> list[discord.Role]:
    """
    Every rank role at or above Recruit.

    Used to open a new match channel to the membership while sign-ups are open,
    without opening it to Unverified.
    """
    floor = config.rank_level(config.MIN_RANK_VERIFIED)
    out = []
    for role in guild.roles:
        level = config.rank_level(role.name)
        if level >= floor:
            out.append(role)
    return out


def admin_roles(guild: discord.Guild) -> list[discord.Role]:
    admin_names = {name.lower() for name in config.ADMIN_ROLES}
    return [r for r in guild.roles if r.name.lower() in admin_names]


def find_role(guild: discord.Guild, name: str) -> discord.Role | None:
    target = name.strip().lower()
    return discord.utils.find(lambda r: r.name.lower() == target, guild.roles)


def find_category(
    guild: discord.Guild, name: str
) -> discord.CategoryChannel | None:
    target = name.strip().lower()
    return discord.utils.find(
        lambda c: c.name.lower() == target, guild.categories
    )


class MissingPermission(Exception):
    """Raised by interaction guards; the caller turns it into an ephemeral reply."""

    def __init__(self, message: str):
        super().__init__(message)
        self.message = message


def require_lead(member: discord.Member) -> None:
    if not can_lead(member):
        raise MissingPermission(
            f"You need to be **{config.MIN_RANK_TO_LEAD}** or above to create a match."
        )


def require_match_control(member: discord.Member, leader_id: int) -> None:
    if not controls_match(member, leader_id):
        raise MissingPermission(
            "Only the **match leader** or an **admin** can do that."
        )


def require_map_editor(member: discord.Member) -> None:
    if not can_edit_maps(member):
        raise MissingPermission(
            "Only **map editors** and **admins** can change map data."
        )
