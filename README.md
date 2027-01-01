# home_kiosk (Home hub)

My household's own dashboard: a website for the laptop and the phone, and three small touch
panels on my desk, all served by my NAS. It shows the state of the house and the things I keep an
eye on (the NAS and its backups, my portfolio, the news, the media stack, my train, the lights and
the music) and sends the household's alerts to my phone (ntfy, with Telegram as the fallback). It is reachable on the LAN and over
Tailscale only, with no login and nothing exposed to the internet.

> **A personal project.** This is built for one household: my NAS, my devices, my accounts and my
> routines. It is not a product, it makes no attempt to be configurable for anyone else, and there
> is no guide to running it elsewhere. The code is here to read and to borrow from under the
> [MIT license](LICENSE); issues and pull requests are not expected.

## What it does

The pages sit in six spaces in the top bar (Now, Home, House, Read, Money, Kitchen), each with its pages as tabs; on a phone, a tab bar holds Now, Home, House and Read, and More the rest. Ask is beside the spaces and Settings behind the menu. The addresses from before the spaces (`/nas`, `/alerts/<id>`) still lead to their page. Today and House's overview open with what needs a look (the hub's open alerts, each with the way to its page), the rest in one line; a dot on a space or tab marks where.

| Section | What it does |
|---------|--------------|
| Home | Status at a glance: the washer and dryer while one runs or is done (ConnectLife), today's calendar (iCloud and subscribed calendars, the next event with a countdown and the day as a ribbon), NAS health, portfolio, latest news, last backup, services, the weather (rain in the next 2 hours, from Buienradar), and the outside services the house depends on; on train-day mornings (Monday to Friday unless changed in Settings, Train) my train to work until it leaves (NS: delay, platform, cancellation with the next direct train, works on the route), and the evening before when tomorrow's train has a problem, with Telegram warnings for both |
| Ask | A chat with the house: Claude (Haiku) answers from the hub's own data with the same tools Claude Code gets over MCP, and shows a change (lights, music, reminders, a wrong episode) as a card that only happens after Confirm. The conversation stays in the browser; every question counts against the monthly AI cap |
| Sleep | Last night from the COROS watch (score, time asleep and in bed, bedtime, HRV), its stages through the night, and the last two weeks against the week's average |
| News, Saved | Feeds read in the hub (text only, images through the hub), search, read state; Readeck bookmarks in the same reader |
| Portfolio | Ghostfolio overview: value history, holdings, allocation, holding detail, markets; **Update from DEGIRO** imports new trades |
| Invoices | One invoice a quarter: costs passed on at cost price plus a fee, as a branded PDF; drafts start from the last one, Mark sent locks them and files the PDF in Paperless, Mark paid closes them; who sends and who pays in Settings, Invoices |
| NAS, Proxmox, Docker, Backups | Live figures and history, the UPS and its power cuts, the second server (a Proxmox laptop: CPU, memory, temperatures, battery), what is public on the internet, container load and image updates, rclone runs per volume, storage box space, database dumps, the GitHub mirror, and the backup another NAS sends here each night (late after 3 days) |
| Media | What needs attention in the media stack, from Sonarr and Radarr: downloads with poster, progress and time left (stalled or failed ones with their reason), aired episodes that are missing, and what airs in the coming week; recently added episodes, where a wrong one is replaced in one tap after a confirm step (its file deleted, the release blocklisted, a search started, then followed until the new one is in); Seerr's requests and where they stand, who watched how much in 30 days (Tracearr) and the library's size |
| Services | Links to every app, LAN or Tailscale depending on how the hub was opened, with live stats; my websites as 30-day uptime rings from Uptime Kuma |
| Outside | The status of GitHub, Cloudflare, Docker Hub, Tailscale, Hetzner, TransIP and Proton with any open incident and running maintenance |
| Music | Spotify: what plays, the controls, my devices and favourites, and waking the living room Apple TV to play there |
| Air | The living room's temperature, humidity, CO₂ and fine dust (IKEA ALPSTUGA), with CO₂ over the last 8 hours |
| Laundry | The washer and dryer through ConnectLife, also while they are off: program, time left, door and connection |
| Apple devices | The Apple TVs and HomePods per room, the Thread network between them, and what plays |
| Games | Our card, dice and board games with their number of players, playing time and manual: add one with its PDF, read it page by page, zoom in, and share or open the PDF |
| Tailscale | The tailnet as a map around the NAS and every device on it: MagicDNS name, addresses, direct, relay or idle, exit node, last seen, and tailscaled's own health warnings (read-only, from the NAS's tailscaled) |
| Repos | GitHub repos: mine, Hubble and GEWIS, with the backup status of each mirrored repo and when each token expires |
| Alerts | Every message the hub sends and where it went (ntfy or Telegram), ntfy on or off, quiet hours, routing for Telegram, and the hub's own alert rules; an open alert can be dismissed until it resolves (off the hub's pages, the dots, the briefing and /status, with Undo). Messages are listed by day, folded to their title; the rules, delivery and sending a message of your own sit under Settings on the same page. Each message has its own page for 7 days (`/house/alerts/<id>`, where a tap on a notification leads): the full text, its picture, whether the problem is still open, an explanation on request, links onward and earlier messages |
| Settings | One page per section (`/settings/<section>`): service catalog, news feeds, which calendars show, Spotify and its favourites, which board is which desk panel, and the wording of every message (folded by group; templates with a live preview, the phone's ntfy banner beside it, and a test send) |

The hub is also the household's one sender of alerts (backup reports, container updates, uptime,
its own alert rules and a weekday portfolio report): to the ntfy app on my phone through the NAS's
own ntfy, one topic per category, and to Telegram only when ntfy fails. Disk and storage alerts,
big portfolio moves, the Portfolio report and the morning briefing come with a picture painted by
the hub (percentages only). The Telegram bot answers a few commands. Every
night it mirrors my GitHub repos into the NAS backups and makes a copy of its own database.

The **desk panels** are three 4" ESP32-P4 touch screens that show the hub's cards: Now and
House on the desk (the time and weather, my train, the calendar, headlines, now playing, the
NAS and the portfolio) and Door by the front door (the day ahead).

**Phone widgets** made in the Claude app read small JSON answers from `/api/widget/*`
(running, headlines, portfolio in percentages only, the stock spotlight), over the hub's
Tailscale HTTPS address; see [docs/operations.md](docs/operations.md#home-screen-widgets-claude-app). The old 720×1280 desk carousel still lives at `/kiosk/`.

## How it fits together

| Path | What it is |
|------|------------|
| `collector/` | Python API (FastAPI, APScheduler, SQLite in `/app/data`): collects, caches and serves everything under `/api` |
| `web/` | The hub (React, TypeScript, Vite, Tailwind) |
| `dashboard/` | The old kiosk carousel, served at `/kiosk/` |
| `caddy/Caddyfile` | One origin on :8083: the hub, `/kiosk/`, and `/api/*` to the collector |
| `panels/` | Firmware for the three ESP32-P4 desk panels, and tools to flash and screenshot them |
| `e2e/` | Playwright tests against the built image, desktop and mobile |
| `docs/` | Design mockups, the original kiosk spec, the desk panel research, and my [operating notes](docs/operations.md) |

Every collector job caches its last good result; when a source fails the hub keeps showing it,
marked as out of date. Writes (settings, Readeck, alerts, lights, music, replacing an episode
in Sonarr, the DEGIRO import) only accept same-origin JSON requests. The household's own
settings (hosts, places, devices) live in a config file outside the repo;
`collector/config.yaml` is an example. Pushes to `main` build the images that the NAS picks up
nightly.

## Developing

```bash
# collector
cd collector && python -m venv .venv && . .venv/bin/activate && pip install -e '.[dev]'
ruff check . && pytest
uvicorn app.main:app --reload --port 8000

# web (proxies /api to HUB_API, default http://localhost:8000)
cd web && npm install && npm run test:run && npm run lint && npm run build
npm run dev

# end to end: builds and runs the dashboard image, so Docker must be running
cd e2e && npm ci && npx playwright test

# design tokens: edit tokens/tokens.json, then write web/src/index.css and the panels' tokens.h
node tokens/build.mjs
```

My notes on configuring, deploying and running it (the NAS, the panels, the port scan) are in
[docs/operations.md](docs/operations.md).

## License

MIT, see [LICENSE](LICENSE), except for these third-party files:

- Service icons in `web/src/assets/icons/` come from
  [homarr-labs/dashboard-icons](https://github.com/homarr-labs/dashboard-icons) (Apache-2.0, license
  in that folder).
- The fonts (Instrument Sans, JetBrains Mono) in `web/src/assets/fonts/`,
  `dashboard/assets/fonts/` and `panels/firmware/fonts/` are under the SIL Open Font License 1.1
  (`OFL.txt` beside them).
- `panels/firmware/components/esp_driver_ppa/` is ESP-IDF's PPA driver (Apache-2.0, Espressif;
  SPDX headers in its files) with one marked change, explained in its README.
