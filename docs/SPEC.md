# Strike Force WW3 — Match Bot Spec

Working spec. Built from observed behaviour of the previous bot (SFAI) and its
successor (Marshall).

**Scope, deliberately load-bearing:** this bot talks to Discord and nothing
else. No connection to Conflict of Nations, no game credentials, no reading game
state, no lobby search. Everything it knows, a member typed into a form. Any
feature that would read from Bytro's servers does not belong in this codebase.

---

## 1. Server context

**Server:** Strike Force WW3 (~350 members), competitive CoN alliance, top-50
globally ranked.

### Rank ladder (low → high)

| # | Rank | Notes |
|---|------|-------|
| 0 | Unverified | On join. Verify + apply for Recruit. |
| 1 | Recruit | Not a full member. Plays maps to earn promotion. |
| 2 | Soldier | Full member. 2+ games. |
| 3 | Corporal | **Can lead maps.** 4+ games. |
| 4 | Corporal First Class | Must lead before promotion. |
| 5 | Brigade | Assists organising squads. |
| 6 | Sergeant | First rank with real power. Can apply for Map Master. |
| 7 | Sergeant First Class | Mentors lower ranks. |
| 8 | Master Sergeant | Officer tier entry. |
| 9 | Second Lieutenant | Officer. |
| 10 | Lieutenant | Higher leadership. |
| 11 | Captain | Can apply Battalion Commander / Adjutant. |
| 12 | Commander | Moderation powers. |
| 13 | Colonel | Max 4 spots. |
| 14 | General | Founders. Advanced moderation. |
| 15 | General Captain | Second-in-command. |
| 16 | Chief of Staff | Server owner. Final decision maker. |

Other roles: `Admin`, `Appy`, `Sapphire`, `Systems Officer`, `Map Master`,
`Marshall` (bot).

**Gates**
- Create a match — `Corporal`+
- See an open match channel and register — `Recruit`+
- Leader/admin controls — match leader, or any role in `ADMIN_ROLES`
- Edit map data — `MAP_EDITOR_ROLES` (admins + Map Master + Systems Officer)

Ranks are matched by role **name**, case-insensitively. Renaming a rank in
Discord keeps working as long as the new name is in `config.RANKS`. A rank
renamed to something unlisted stops counting — fails closed, not open.

### Category layout

| Category | Contents |
|---|---|
| `Command-Post` | Staff: `#match-hub`, handbooks, logs, `#sipping-champagne` (11 admins) |
| `PREGAME` | New match channels, pre-lobby |
| `1X / 4X / 8X GAMES` | Live matches, named by game ID |
| `Victory Wall I…IV` | Archived wins (currently IV) |
| `Loss Log I…II` | Archived losses (currently II) |

Discord caps 50 channels per category. The bot rolls over to the next numbered
wall/log at 48, creating it if absent.

---

## 2. Match lifecycle

```
#match-hub          PREGAME                  {speed} GAMES        Victory Wall / Loss Log
    │                  │                          │                        │
 Create Match ──► channel created ──► Lock ──► Start Game ──► End Game ──► archived
  (wizard)        Command Center      Roster    (+game code)   (won/lost)  (+field reports)
                  + Registration
```

### Stage A — Create Match (`#match-hub`)

Pinned **Match Hub** panel: `🗺 Create Match` · `📖 Help`.

Wizard is ephemeral, breadcrumb on every step, `◀ Back` throughout:

```
Game Type → [Mode] → Region → Timezone → Time → Confirm
```

**Mode step only appears when the game type has more than one mode** (e.g.
WW3 4X has Normal and Apocalypse). Single-mode types skip it, so the common
path stays the five steps leaders already know.

- **Game Type** — only types with country data are offered. Empty shells stay
  hidden until an admin fills them in.
- **Region** — from that game type's table
- **Timezone** — defaults to the leader's local (shown as e.g. UTC+1)
- **Time** — start date / hour / minute dropdowns. `Confirm Time →` stays
  disabled until all three are set. End = start + 1h.
- **Confirm** — summary → `✅ Confirm & Create` · `❌ Cancel` · `◀ Back`

On confirm:
1. Create `{gametype-slug}-{region-slug}-{leader}` in `PREGAME`
2. Create a Discord scheduled event
3. Post + pin the **Command Center**
4. Ephemeral `✅ Match created!` linking the channel

### Stage B — Sign-ups (match channel)

**Command Center** — pinned, re-summonable, refreshes on every roster change:

```
🎯 Command Center · {Region}
{Game Type} · 👑 @{leader}
📝 Sign-ups open — {n} registered

🪖 Squad ({n})
{roster, or "Nobody yet — click Register below."}

🌍 Countries free ({n})
{colour}{Country} ({cities}) · …

🎖 Slots left
Military: {remaining}
Squad: {remaining}

Available Actions
Anyone — 📋 Register · 👥 Print Registrations
Leader/Admin — 🔒 Lock Roster · 🚪 Remove Player · 📅 Edit Schedule · ❌ Cancel Match

🟥 Eastern · 🟦 European · 🟨 Western · (n) = cities
```

**Doctrine colours:** 🟥 Eastern · 🟦 European · 🟨 Western. Unknown doctrine
renders ⬜ until an admin sets it.

**Visibility while unlocked:** every verified member (Recruit+) can see the
channel and register.

#### Registration — ephemeral, 2 steps

**Step 1 — Squad Role**
- Match Leader: auto-assigned `Leader`, goes straight to Military Role
- Everyone else: `Scout` (max 1) · `Spy` (max 1) · `Soldier` (unlimited)
- Scout and Spy are both optional — a match can run with zero of either
- **Military Role** — one of exactly five: Ground Support · Strike Group ·
  Task Force · Aerial Command · Combat Wing. Never free text.
  **Spy may register with no military role.**

**Step 2 — Countries**
- `Primary Country…` (required) + `Secondary Country (optional)…` (`— None —`)
- Rendered as `Name` / `{Doctrine} · {n} cities`
- Taken countries (primary *and* secondary) drop off everyone else's list
- **Spy is exempt from the region restriction** — may pick any country on the
  whole map. That pool exceeds Discord's 25-option select cap, so the Spy gets
  a region select first, then a country select.

Confirmation card shows avatar + Primary / Secondary / Military / Squad, with
`🚪 Withdraw`.

#### Print Registrations (anyone)

Player list with roles and picks, then the remaining available countries with
doctrine and city count, then `{n} player(s) registered`.

#### Roster Panel (Leader/Admin, ephemeral)

One toggle per registered player — green ✅ keep / red ❌ cut — with a live
`Selected: n / n` counter, then `🔒 Lock Roster` · `Close`.

**Squad cap varies by game type** (Overkill = 3, default 5).

### Stage C — Lock Roster

- Channel narrows to **kept players + admins**
- Command Center changes state; leader's pinned menu now offers `Start Game`

Squad waits for the scheduled time and finds a lobby **manually, in-game**. The
bot plays no part in this.

### Stage D — Start Game

Leader clicks `Start Game` → modal for the **game code** (the game's own numeric
ID, e.g. `10884719`).

1. Rename channel to `{gameid}-{leader}`
2. Move to `{speed} GAMES` — 1X / 4X / 8X
3. `End Game` becomes available

**Speed:** taken from the game type. Types with no speed in the name
(Flashpoint, Overkill, Battleground USA, Rising Tides, Civil War America,
Rising Sun Apocalypse, Nuclear Winter, Blood and Oil, Middle East Conflict)
are **1X**. No 8X game type has surfaced yet — the category exists, so an 8X
type is presumably among the tables we don't have. Settable per type in the
map editor if one turns up.

### Stage E — End Game

`End Game` → **won or lost?** → field report flow, one player at a time, then
an overall block.

#### Field report format

```
ID: @{player}
Rank: @{rank role}
Nation: {country}
Squad Role: {Leader|Scout|Spy|Soldier}
Military Role: {one of the five, or blank for Spy}
Strategy: {x}/3
Strength: {x}/3
Activeness: {x}/3
Communication: {x}/3
Leadership: {x}/2        ← Leader only
Followed Orders: {x}/2   ← everyone else
Difference Maker: {x}/1
Score: {total}/15
Comments: {free text}
```

- Scores in **0.5 steps**
- Leader is marked on Leadership; everyone else on Followed Orders. Total /15.
- **10/15 is a standard game.** (>9/15 plus a win is the Recruit→Soldier bar.)
- Squad role, nation and military role are **carried through automatically from
  the registration** — the old reports drifted (`Military Role: Air`) because
  they were typed by hand. The bot won't let that happen.
- Written by the **map leader**, for everyone including themselves. Admins can
  write or override.
- Posted in the **match channel**, as the last message before archive.

Then one **Overall Comments** block for the match.

### Stage F — Archive

Channel moves to `Victory Wall {N}` or `Loss Log {N}`, rolling to the next
numbered category when the current one fills.

---

## 3. Other behaviours

| Control | Behaviour |
|---|---|
| **Edit Schedule** | Changes the game time, updates the Discord scheduled event, **pings registered players** |
| **Cancel Match** | Deletes the channel |
| **Reminders** | **1 hour** and **15 minutes** before start |
| **Help** | Handbook covering every button. Admins on standby. |

**UI principle:** buttons and menus, not slash commands. A meaningful share of
the membership is not technical, so nothing important may be reachable *only*
by typing a command. Slash commands exist as a fallback to re-summon panels
(`/commandcenter`), never as the only route to an action.

---

## 4. Map data

`data/maps.json` — 17 game types, 63 regions, 568 country rows. **7 populated,
10 empty.** The previous developer retained the rest.

Empty game types stay hidden from the wizard. They are filled in from inside
Discord via the **admin map editor** — add game type / region / country, or
paste in bulk:

```
Brazil, European, 8
Japan | Western | 6
Blankdoctrine,,5
```

Accepts `,` `|` `-` as separators. Doctrine may be blank. Bad lines are
reported individually rather than silently dropped.

This is the deliberate answer to not having the full data: **no code change or
redeploy is ever needed to add a map.**

| Populated | Empty |
|---|---|
| WW3 4X, WW3 Apocalypse 4X, WW3 1X, Flashpoint, Battleground USA, Overkill, Solar Flare 1X | Rising Tides, Civil War America, Pacific Theater 4X, Pacific Theater 1X, Rising Sun Apocalypse, Nuclear Winter, Blood and Oil, Middle East Conflict, Solar Flare 4X, WW3 Underworld Protocol 1X |

---

## 5. Career stats

Not surfaced yet, but recorded from day one — history you don't save is
unrecoverable. `db.player_stats()` and `db.leaderboard()` already compute:

- games played
- wins / losses / win rate
- average score

Wire them to a `/profile`-style panel when you want it.

---

## 6. Build status

| Component | State |
|---|---|
| `config.py` — ranks, gates, roles, scoring, colours | ✅ done |
| `core/mapdata.py` — map tables, atomic writes, bulk parser | ✅ done |
| `core/db.py` — matches, registrations, field reports, stats | ✅ done |
| `core/permissions.py` — rank gates | ✅ done |
| `core/channels.py` — category/channel creation, lock, archive rollover | ✅ done |
| `core/scheduling.py` — scheduled events, UTC-offset timezones | ✅ done |
| `views/common.py` — embed styling, long-field splitting | ✅ done |
| `views/hub.py` + `views/wizard.py` — Match Hub panel + Create Match wizard | ✅ done |
| `views/command_center.py` — Command Center panel | ✅ done |
| `views/registration.py` — Registration flow + Print Registrations | ✅ done |
| `views/roster.py` — Roster panel + lock + Remove Player | ✅ done |
| `views/lifecycle.py` — Edit Schedule / Cancel / Start Game / End Game | ✅ done |
| `views/fieldreport.py` — Field report flow + archive on completion | ✅ done |
| `views/mapadmin.py` — Admin map editor (`/mapeditor`) | ✅ done |
| `views/handbook.py` — Handbook (Help button + `/handbook`) | ✅ done |
| `tasks/reminders.py` — Reminders (1h / 15m) | ✅ done |
| `bot.py` — entrypoint, persistent-view re-attach, slash fallbacks | ✅ done |

All components are implemented against this spec. It has been syntax- and
import-checked and exercised against an in-memory database and the real
bundled map data, but **not yet run against a live Discord gateway** — do a
supervised test run in a scratch server before pointing it at production (see
README "First run checklist").

---

## 7. Open questions

- [ ] Which game type is 8X? (Category exists; no known type maps to it.)
- [x] Full `/help` handbook contents — written in `views/handbook.py`; edit
      freely, it's plain text.
- [ ] Country/region tables for the 10 empty game types — fill via `/mapeditor`.
- [x] Scout uses the same field-report category set as Soldier (Followed
      Orders, not Leadership) — no separate set was specified, so it wasn't
      built.
- [x] On Edit Schedule, the reminder flags **do** reset, so 1h/15m fire again
      against the new time.

### Implementation assumptions made while filling in the ⏳ rows

These weren't fully pinned down in the spec text. Each is easy to change --
the file/function to edit is named so you're not hunting for it.

- **Military role slots are unique per match** (each of the five roles can be
  held by at most one player, mirroring Scout/Spy's cap of 1). This is what
  makes "Military: {remaining}" on the Command Center meaningful. If military
  roles should instead be unlimited, drop the `taken_military_roles` check in
  `views/registration.py::_military_role_step`.
- **Squad slots remaining** = the game type's squad cap minus everyone
  currently registered (not just kept). See `views/command_center.py::build_embed`.
- **Timezone step** is a fixed UTC-offset picker (`core/scheduling.py`), not a
  real IANA timezone, because Discord doesn't expose a member's actual
  timezone to a bot. Times shown to *other* players always use Discord's own
  `<t:...>` markup, so this only affects the leader's own data-entry
  convenience during the wizard.
- **Cancel Match and Edit Schedule** stay available through both `signups`
  and `locked` states (a leader might need to reschedule or bail after
  locking, before the game starts). Restricting either to `signups` only is a
  one-line change in `views/command_center.py::build_view`.
- **Field reports post as embeds** (one per player + one overall), sent
  together as the channel's last message(s) before archiving, rather than the
  literal plaintext block shown in the spec's example -- same fields, more
  legible in Discord. Swap `views/fieldreport.py::_report_embed` for a plain
  string if you want the exact original formatting.

---

## 8. Operational notes

- Create the bot application under a **Discord Team**, not a personal account.
  Developer Portal → Teams. This is the structural fix for the situation that
  prompted the rebuild: the application survives any one person leaving.
- Keep `.env` out of version control (already in `.gitignore`).
- `data/strikeforce.db` is the only irreplaceable file. Back it up.
