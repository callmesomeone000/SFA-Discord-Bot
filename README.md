# Strike Force WW3 — Match Bot

Discord bot for running competitive Conflict of Nations matches: creating match
channels, managing sign-ups and rosters, tracking a match through its lifecycle,
and recording field reports.

**Scope, deliberately:** this bot talks to Discord and nothing else. It does not
connect to Conflict of Nations, read game data, act on any game account, or see
anything inside a game. Everything it knows, a member typed into a form. Please
keep it that way — any feature that would read from Bytro's servers does not
belong in this codebase.

---

## Setup

```bash
python -m venv .venv
.venv\Scripts\activate          # Windows
pip install -r requirements.txt

copy .env.example .env          # then paste your bot token in
python tools\seed_maps.py       # builds data\maps.json
python bot.py
```

### Bot application setup (Discord Developer Portal)

Create the application under a **Team**, not a personal account, so the bot
survives any one person leaving. Developer Portal → Teams → create a team → make
the application owned by it → add your trusted admins.

Required gateway intents: **Server Members**.

Required permissions: Manage Channels, Manage Roles, Manage Events, Send
Messages, Embed Links, Manage Messages (to pin panels), Read Message History.

---

## Layout

```
config.py              ranks, roles, categories, scoring bands, colours
bot.py                 entrypoint

core/
  mapdata.py           game types -> regions -> countries (data/maps.json)
  db.py                SQLite: matches, registrations, field reports
  permissions.py       rank gates
  channels.py          category/channel creation, locking, archive rollover
  scheduling.py        Discord scheduled events + timezone-offset handling

views/
  common.py            shared embed styling
  hub.py               Match Hub panel (Create Match / Help)
  wizard.py            Create Match wizard
  command_center.py    the pinned per-match panel + its button routing
  registration.py       registration flow, Print Registrations, withdraw
  roster.py            Lock Roster panel + Remove Player
  lifecycle.py         Edit Schedule / Cancel / Start Game / End Game
  fieldreport.py        field report flow + archiving on completion
  mapadmin.py           admin map editor (/mapeditor)
  handbook.py           static help content

tasks/
  reminders.py          1h / 15m reminder loop

tools/
  seed_maps.py         (re)build data/maps.json from bundled tables

data/
  maps.json            live map reference data — edited from inside Discord
  strikeforce.db       SQLite (gitignored)

docs/
  SPEC.md              behaviour spec (see "Implementation assumptions" for
                        judgment calls made while building this out)
```

## First run checklist

This code has been import-checked and exercised against an in-memory
database and the real bundled map data, but has **not** been run against a
live Discord gateway. Before pointing it at your real server:

1. Set up a **scratch/test server** first, with the roles and categories
   named exactly as in `config.py` (or edit `config.py` to match your names
   — see "Ranks" below).
2. `pip install -r requirements.txt`, fill in `.env`, `python tools/seed_maps.py`,
   `python bot.py`.
3. Post `/matchhub` once in your `#match-hub` channel (admin-only command) —
   this pins the panel.
4. Walk the whole lifecycle once yourself: Create Match → Register a second
   test account → Lock Roster → Start Game → End Game → field report → check
   the channel lands in the right archive category.
5. Only then repoint `GUILD_ID` and the bot token at your live server.

---

## Map data

`data/maps.json` holds 17 game types. Seven arrived with full country tables;
the rest are empty shells and stay hidden from the Create Match wizard until
someone fills them in. Fill them from inside Discord via the admin map editor —
no code change, no redeploy. Country lines can be pasted in bulk:

```
Brazil, European, 8
Japan | Western | 6
```

Doctrine may be left blank if unknown; it renders as a grey block until set.

**Doctrine colours:** 🟥 Eastern · 🟦 European · 🟨 Western

---

## Ranks

Corporal and above can create a match. Recruit and above can see an open match
channel and register. Once the roster is locked, only kept players and admins
can see the channel.

Rank roles are matched by **name**, case-insensitively, against `config.RANKS`.
Rename a rank in Discord and it keeps working — as long as the new name is in
that list. A rank renamed to something unlisted stops counting as a rank, which
locks people out rather than letting them in.

---

## Field reports

Written by the map leader at End Game, posted in the match channel as the last
message before it archives. Scored in 0.5 steps, total /15:

| Category | Max | Who |
|---|---|---|
| Strategy | 3 | everyone |
| Strength | 3 | everyone |
| Activeness | 3 | everyone |
| Communication | 3 | everyone |
| Leadership | 2 | leader only |
| Followed Orders | 2 | everyone else |
| Difference Maker | 1 | everyone |

10/15 is a standard game.

Reports are kept after archive so career stats (games played, win rate, average
score) can be computed later.
