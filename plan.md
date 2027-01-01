# Home hub: plan

home_kiosk grows from a 720×1280 desk carousel into **Home hub**: the household's main website
for news, portfolio, NAS and Docker health, backups, service links and all Telegram alerts. One
responsive app for laptop and mobile, with viewing and managing in the same place. The Pi kiosk
keeps running throughout.

The original kiosk build spec (Pi hardware, kiosk setup, Ghostfolio pitfalls, collector
endpoints) is kept as-is in [docs/kiosk-build-spec.md](docs/kiosk-build-spec.md).

Approved mockups (2026-09-30): Home, News (list + reader), Alerts. Screenshots live outside the
repo in `~/Pictures/pr-screenshots/home_kiosk/2026-09-30-mockups/`.

---

## 1. Decisions

| Topic | Decision |
|---|---|
| Backend | Keep the Python collector (FastAPI + APScheduler + SQLite), grown into the hub API. No Spring Boot, no MariaDB. |
| Frontend | New `web/` app: React + TypeScript + Vite + Tailwind + React Router, same family as community-cafe-web. |
| Serving | The existing Caddy `dashboard` image on :8083 serves `web/` at `/`, the old carousel at `/kiosk/`, and proxies `/api/*`. |
| Access | No login. The network is the boundary: LAN and Tailscale only, never through cloudflared. |
| HTTPS | `tailscale serve` (nas-docker `tailscale/serve.json`): the hub on 443, each service on its port plus 10000, so the plain `http://100.x:<port>` addresses keep working. Links read the served ports from tailscaled. Transmission stays HTTP. |
| Link hosts | Chosen in the browser from `location.hostname`: `*.ts.net` or `100.x` means Tailscale links, anything else means LAN links (`192.168.1.10`). |
| Style | Dark first, neo-minimal since M38: near-black (`#050506`) with a faint grain and one violet glow at the top, content in flat cells with hairline edges, large light figures, page titles fading to grey; violet accent (`#7C6CF2`), comfortable density. Tokens in `tokens/tokens.json`. |
| Type | Instrument Sans with tabular figures for all numbers. JetBrains Mono only for technical values (container names, hosts, commands). Both self-hosted. |
| Navigation | Six spaces since M38 (Now, Home, House, Read, Money, Kitchen) in a top bar, each with its pages as tabs; Jump to (⌘K) and Ask on the right, Settings behind the menu; a dot where something needs a look. Phone: a floating tab bar (Now, Home, House, Read, More; More holds Money, Kitchen, Ask and Settings). Old addresses redirect. |
| Brand | Text only: "Home hub" with the NAS host name as subtitle. No logo. |
| Settings | Editable in the app, stored in SQLite. `config.yaml` only seeds defaults on first start. |
| Article reading | Backend extraction with trafilatura, cached in SQLite; falls back to "Open original". Readeck stays as "Save for later". |
| Search | News only. |
| Container actions | Out of scope; use Dockge. The Docker socket stays read-only. |
| Pi kiosk controls | Out of scope for now (dimming, rotation choice). Superseded 2026-10-09: three ESP32-P4 desk panels replace the Pi kiosk, with rotation, night hours and touch controls (M16). |
| Home control | Hue Bridge local API only, no cloud; Apple Home follows through the bridge (M17). |
| Music | Spotify Web API with the owner's Premium account; any device on the account (M18). |
| Service logins | Sonarr, Radarr, Prowlarr: "Disabled for Local Addresses" plus "Trust CGNAT IP Addresses" (covers Tailscale). Apps with real accounts rely on long-lived sessions plus a password manager. No SSO for now. |
| Bookmarks | External links live in the service catalog (a `url` instead of a port), editable in Settings; homepage's three bookmarks were migrated. |
| Telegram | The hub owns the bot token (NAS-only `.env`). Two chats, as today: **NAS alerts** and **Portfolio**. The bot only accepts commands from those chats. Since 2026-11-02 (M31) only the fallback when ntfy fails. |
| Notifications | The NAS's own ntfy (nas-docker), one topic per category, read by the ntfy app on the owner's iPhone; instant delivery through ntfy.sh with only message ids leaving; a tap opens the message's page in the hub for 7 days (M31). |

## 2. Architecture

```
                 ┌──────────── NAS (Docker) ────────────┐
 browser ──LAN──►│ dashboard (Caddy :8083)              │
 phone ──TS────► │   /        → web/ (React)            │
 Pi kiosk ──────►│   /kiosk/  → old carousel            │
                 │   /api/*   → hub API (:8000)         │
                 │                                      │
                 │ hub API (Python, SQLite)             │
                 │   sources: ghostfolio, feeds, nas,   │
                 │   docker, scrutiny, readeck, arr/    │
                 │   jellyfin/immich widgets, backups   │
                 │   jobs: collectors, alert rules,     │
                 │   reports, Telegram bot (polling)    │
                 └──────────────┬───────────────────────┘
   backup.sh ── POST /api/notify, /api/backup/runs ──┘
   watchtower ─ shoutrrr generic webhook ───────────┘
   uptime-kuma  webhook notification ───────────────┘
```

Telegram uses long polling (`getUpdates`), so no inbound webhook and no public URL is needed.

## 3. Milestones

Each milestone is a series of small steps. Every step: tests, build and lint green, one proposed
commit message, screenshots for visual changes.

**M1. Foundation**. **Done 2026-09-30.**
- `web/` app shell: sidebar and bottom tab bar, routes for every section (empty states), design
  tokens from the mockups, self-hosted fonts.
- Caddy: `web/` at `/`, carousel at `/kiosk/`. Existing `/api/*` responses unchanged.
- Tests: pytest for the backend (starting with the existing sources), Vitest + Testing Library for
  `web/`, Playwright (desktop + mobile) in `e2e/`.
- CI: lint and test both parts, build both images as today.

**M2. Home, services and links** (retires homepage). **Done 2026-09-30.**
- Service catalog (name, group, icon, port, container, widget type), editable in Settings.
- LAN / Tailscale link resolution; `tailscale serve` HTTPS per service.
- Status from the Docker socket plus an HTTP check.
- Widget adapters one per service: Jellyfin, Immich, Jellyseerr, Sonarr, Radarr, Bazarr,
  Prowlarr, Transmission, SABnzbd, Uptime Kuma, Scrutiny. API keys in the hub `.env`.
- Home page per the mockup. Then the homepage stack is removed from nas-docker.

**M3. NAS and Docker**. **Done 2026-10-01.**
- Host metrics and storage runway (existing), disk health from Scrutiny.
- Per-container CPU, memory and network from the Docker stats API, 24h history.
- Image update history: the hub notices when a container is recreated from a new image (Watchtower
  or Dockge), so no Watchtower webhook is needed.

**M4. Backups**. **Done 2026-10-01.**
- `backup.sh` appends a JSON run record (per volume: result, duration, bytes, errors) to
  `rclone/config/backup-runs.jsonl`, which the collector reads from its read-only mount.
- Backups page: run history, last success per volume, trends. Kuma heartbeat stays.

**M5. Telegram hub**. **Done 2026-10-01.** Decided 2026-10-01: Uptime Kuma keeps its own direct Telegram line for
"hub down" and the backup heartbeat; a problem sends one message when it starts and one when it is
resolved; quiet hours 23:00 to 07:00 hold non-errors for one digest at 07:00; senders post to
`/api/notify` with a shared `NOTIFY_KEY`; the existing bot is kept; bot commands
`/status`, `/backup`, `/portfolio`, for members of the two chats only; rule defaults as below.
- `POST /api/notify` (source, severity, title, body), message log, routing per category to chat,
  templates, quiet hours (errors bypass), compose and send.
- Hub alert rules: disk above 90%, container unhealthy or restart loop, backup missing for 26h,
  SMART warning, optional portfolio move.
- Two-way bot: `/status`, `/portfolio`, `/backup`, `/mute`.
- Migrate senders one at a time: backup.sh, watchtower, Uptime Kuma, Scrutiny. Then remove the
  token from nas-docker and rotate it in BotFather.

**M6. News reader**. **Done 2026-10-02.**
- Full feed list with group filters, read/unread state, news search, trafilatura reader, Readeck
  save. Feeds editable in Settings.
- Decided 2026-10-01: articles kept 7 days; read state shared and set on open; images proxied by
  the hub; the reader gets text blocks only, never site HTML; the link and every redirect must be
  a public address. Saved lists unarchived Readeck bookmarks (Archived filter), reads them in the
  same reader, offers archive and delete (Readeck's own scheduled delete) and syncs read progress.

**M7. Portfolio**. **Done 2026-10-02.**
- Full Ghostfolio overview: value history, holdings, allocation, holding detail.
- Daily report through M5, which makes stock-bot redundant (retirement when the owner says so).
- Added 2026-10-01: upload a full DEGIRO transaction export on the Portfolio page to bring the
  portfolio up to date, built to need minimal effort when DEGIRO changes its export.
- Decided 2026-10-02: the upload goes into Ghostfolio (Transactions export only). The hub shows a
  preview (new, already there, unknown product) and imports only new orders after confirmation,
  each tagged with its DEGIRO order ID. Existing activities came from a CSV import without those
  IDs, so the hub matches on day, product, type, quantity and price rather than Ghostfolio's
  exact-match check. Columns are found by header name (English and Dutch). The daily report runs
  like stock-bot: 08:30 and 18:30 on weekdays, holdings plus the S&P 500, Nasdaq 100 and AEX.

**M8. Cleanup**. **Done 2026-10-02.**
- Retire stock-bot (removed from nas-docker), update the
  READMEs, copy the stack into nas-docker, and remove the old DEGIRO converter script.
- The `/kiosk/` restyle is postponed: the Pi kiosk is not in use yet.

**M9. Repos** (added 2026-10-01). **Done 2026-10-01.**
- A "Code" sidebar group with a Repos page: tabs Mine (PimVanLeeuwen), Hubble
  (Hubble-Community-Cafe) and GEWIS (only repos with your pull requests or commits). Private repos
  included through read-only fine-grained tokens, one per owner.
- Per repo: description, language, stars and forks, visibility, last push, open pull requests and
  issues, CI state of the default branch, latest release. Archived repos hidden.
- One GraphQL query per owner every 30 minutes, cached; the last good list stays on errors.

**M10. GitHub mirror** (added 2026-10-04). **Done 2026-10-04.**
- A backup of the git history in case GitHub goes away: every repo of PimVanLeeuwen and
  Hubble-Community-Cafe (no forks, archived ones included), nothing of GEWIS. Issues and pull
  requests are not kept.
- Runs in the collector (it already has the tokens and the owner list), nightly at 02:00 and right
  after a start that missed a night. Bare `git clone --mirror` per repo in
  `/volume3/backups/github/<owner>/<repo>.git`, which the 03:00 rclone run takes to Hetzner.
- An exact copy, by choice: a repo deleted on GitHub is deleted from the mirror, and force-pushes
  overwrite history. No protection against git mistakes.
- The hub's read-only tokens are reused; git gets them as an HTTP header through the environment,
  so they are never written into the mirrors (or the backup).
- Shown on the Backups page (a GitHub mirror card) and per repo on the Repos page. A failed run
  sends a Telegram message; the backup_missing rule also covers the mirror, and `/backup` lists it.

**M11. Message templates** (added 2026-10-04). **Done 2026-10-08.**
- Settings → Messages: the wording of the alert rules (and Resolved), the portfolio report, the
  GitHub mirror failure, and the messages from the NAS (backup, Watchtower, Uptime Kuma) is
  editable. Bot replies and messages typed on the Alerts page are not.
- One text per message with `{placeholders}` and `<b> <i> <u> <s> <code> <pre>`; repeating parts
  (holdings, indices, backup volumes, updated containers) have their own line template. Values are
  escaped; a line holding only an empty placeholder is left out.
- Only changes are stored (alert setting `templates`); the built-in texts give the messages from
  before. Saving checks placeholders, tags and Telegram's length limit. The editor previews with
  sample values (rendered by the hub) and can send a test to the message's chat, quiet hours or not.
- backup.sh sends its figures in `data`; Watchtower's report lines are read back. Anything the hub
  cannot read goes out as the sender wrote it.
- No emoji (decided 2026-10-08). Telegram has no colours, so the severity is a bold word before
  the title (`{level}`: ERROR, WARNING, OK, INFO) and the portfolio report's holdings and indices
  are one monospace `<pre>` table with padded values; the + and − signs carry the direction.
  Telegram allows no tags inside `<pre>`, so saving checks that too. Texts saved with the old
  `{icon}` and `{dot}` placeholders are rewritten when read.

**M12. Backup hardening** (added 2026-10-08). **Done 2026-10-09.**
- Done 2026-10-08, outside the code: automatic snapshots on the Hetzner Storage Box (Robot). The
  NAS's sftp login cannot delete them, so a bad state that reaches Hetzner by `rclone sync` can
  still be rolled back. RECOVERY.md gets the restore steps from a snapshot.
- Consistent database copies: before the 03:00 sync, a host job on the NAS (outside Docker)
  dumps every live database to a file the sync then takes along: `pg_dump` for Ghostfolio,
  Tandoor and Tracearr through `docker exec`, and a CouchDB dump. The collector writes its own
  SQLite copy with `VACUUM INTO` into its data folder. So neither the rclone container nor the
  collector needs more Docker access (decided 2026-10-09). The job appends a run record with a
  `dumps` entry per database (result, size), shown on the Backups page; a failed dump is an
  error alert.
- Uptime Kuma and Tracearr move from named volumes to bind mounts under `/volume1/docker`, so
  the nightly backup covers them. RECOVERY.md's "not backed up" rows go.
- Restore check, monthly (`host-jobs/restore-check.sh`, root's crontab, the 1st at 05:00):
  downloads the database dumps and the hub's database copy from Hetzner and compares them byte
  for byte with the local files, then restores the Ghostfolio dump into a throwaway Postgres and
  opens the hub copy in a throwaway collector container (the live images, no network). Each run
  is a record in `restore-checks.jsonl`; the Backups page shows "last verified restore" and the
  backup_missing rule warns when the newest check failed or the last good one is older than 45
  days (editable).
  Decided 2026-10-23: a check can be asked for from the hub's Backups page only ("Run a check
  now"; not from the panels): the hub writes `restore-check.request` into its own data folder and
  nas-docker's `host-jobs/restore-check-on-request.sh` (root's crontab, every 5 minutes) renames it
  to `.running`, runs the check and removes it, looking only at whether the file is there; at most
  one check an hour. Built 2026-10-23 (`restore_request.py`, `/api/backups/restore-check`).
- Storage Box space on the Backups page: used and free from `rclone about`, with the same runway
  projection as the NAS storage, and an alert above 85%.

**M13. Health and expiry alerts** (added 2026-10-08). **Done 2026-10-09.**
- Token expiry: GitHub returns `github-authentication-token-expiration` on every API call. The
  hub keeps it per token (Repos and the mirror) and alerts 14 days before, and again at 3 days.
  Shown on the Repos page. (Tailscale keys do not expire on this tailnet, so no rule for them.)
- UPS: the Ugreen US3000 (a DC UPS) is on USB to the NAS. Checked 2026-10-09: UGOS protection
  mode is Standby (below 15% battery it stops all services; the NAS powers off when the battery
  is empty), and its NUT server is on and reachable from the collector as
  `ups0@host.docker.internal:3493`, no login needed. The collector reads `ups.status`,
  `battery.charge`, `battery.charge.low` and `ups.load`. `battery.runtime` reads 65535 (no real
  value) and the voltages are DC, so neither is shown. A tile on the NAS page. Low battery is
  `LB` or charge at or below `battery.charge.low` (the driver runs with `ignorelb`).
- The router is not on a UPS, so alerts cannot reach Telegram during a power cut. The hub
  records each outage (start, end, lowest charge, whether it reached the 15% stop) and sends one
  message when power and internet are back. UGOS "Auto power-on when power is supplied" must be
  on, or the NAS stays off after a full drain.
- Compose healthchecks for the collector (`/api/health`, run with Python, so no curl in the
  image) and the dashboard (Caddy, with `wget`), so the existing "container unhealthy" rule
  covers the hub itself.

**M14. Privacy hardening** (added 2026-10-08). **Done 2026-10-09.**
- Exposure audit, in two parts (decided 2026-10-09). The tunnel connects outward, so the router
  needs no open port and only Tandoor (`recipes.example.com`) and CouchDB may be public.
  Changed 2026-10-13: CouchDB, Jellyfin (`jellyfin` and `jellyfin-public`) and Uptime Kuma
  (`status`) may be public; Tandoor is reached over Tailscale only, and the UGOS admin (`nas`)
  and the unused `rss` record are taken off the internet.
  1. The collector, every 6 hours, with a read-only Cloudflare API token: the zone's DNS records
     and every tunnel's hostnames; anything that leads to the house (a tunnel route, a CNAME to a
     tunnel, an A/AAAA record on the home IP) and is not on the allowlist is an error alert. Each
     such hostname is also requested over HTTPS, through Cloudflare, as an outsider would.
  2. A nightly GitHub workflow (`exposure-scan`) for the ports: the home IP is dynamic, so the
     runner joins the tailnet as a temporary node (`tag:exposure-scan`, the policy lets it reach
     only the hub's API), asks the hub for the IP, scans every TCP port over the internet and posts
     the result back. Any open port is an error alert, no good scan in 48 h a warning.
  Both show on the NAS page's Exposure card.
- No Docker socket proxy (decided 2026-10-09): not worth the setup for a LAN-only stack.
  Replaced 2026-11-15 after a threat model: the collector parses a lot of internet content, and
  with the real socket a bug there would make it root on the NAS. A `docker-proxy` service
  (wollomatic/socket-proxy) now hands it a filtered socket (GET on the container list, details,
  logs, stats and events only), and the collector runs without capabilities on a read-only
  image (docs/operations.md, Deploying).
- The hub answers only to names it knows (added 2026-11-15, same threat model): the same-origin
  check compares Origin with Host, and DNS rebinding makes a website's own name both. IP
  addresses always pass (a rebinding page cannot use one), as do localhost,
  host.docker.internal, `hub.url`'s name, the Tailscale name read from tailscaled, and
  `hub.host_names`; anything else is a 421.
- CI's actions are pinned to commit SHAs (added 2026-11-15, same threat model): a moved tag of a
  third-party action could otherwise run with the Docker Hub token and push an image Watchtower
  deploys. Dependabot proposes the updates in one pull request a month (github-actions only;
  an exception to "no PRs" of 2026-10-08, as SHA pins do not update themselves). Every workflow
  has a read-only token, and the firmware's build image (espressif/idf) is pinned by digest.

**M15. Weather and app** (added 2026-10-08). **Done 2026-10-09.**
- Buienradar for the home spot: rain in the next 2 hours from
  `gpsgadget.buienradar.nl/data/raintext?lat=52.11&lon=5.18` (5-minute steps) as a bar chart,
  and current weather from the nearest station in `data.buienradar.nl/2.0/feed/json`. Fetched
  by the collector every 5 minutes, cached with `as_of` and `stale`; a Home tile. Buienradar asks
  for attribution, so the tile names it. The kiosk slide moves to the desk panels' Now panel (M16).
- The hub as a real PWA, replacing today's plain "Add to Home Screen" bookmark: a web app
  manifest (`display: standalone`, name, icons, theme colour), iOS safe-area padding, and a
  service worker that caches the app shell and the last API payloads, so the app opens offline
  and shows them as stale. No web push: alerts stay on Telegram. Installed from the Tailscale
  HTTPS address (`*.ts.net`): browsers only run service workers over HTTPS, so on the plain LAN
  address the hub works as before, without offline mode. The service worker leaves `/kiosk/`
  alone. The existing home screen icon has to be removed and added again from the ts.net
  address.

**M16. Desk panels** (added 2026-10-09; replaces the planned Pi kiosk)
- Hardware: three Waveshare ESP32-P4-WIFI6-Touch-LCD-4B (4", 720×720, 5-point touch, Wi-Fi 6 on
  2.4 GHz through an ESP32-C6, 5 V over USB-C or the back header). Ordered 2026-10-09, not
  arrived yet. The microphones stay off in the firmware; the speaker is unused.
- Research, links and shops: [docs/desk-panels.md](docs/desk-panels.md). Clickable mockup of
  the three panels: [docs/desk-panels-mockup.html](docs/desk-panels-mockup.html) (open the file
  in a browser; it is not served by the hub).
- Design is a requirement, not polish (decided 2026-10-09): the panels are for information and
  for home, music and other control, and they must also be beautiful desk pieces. The three read
  as one object: same margins, header line and dot position. Each throws meaningful light: Now
  follows the sky, Home glows in the warm or cool white its lights have
  right now, or the album colours, House stays a
  quiet violet, an error turns all three red. Calm motion, a few large type sizes, nothing below
  24 px. Every screen is checked on a real panel (photos) before it ships, not only in tests.
  Details in [docs/desk-panels.md](docs/desk-panels.md#design).
- Roles, editable in the hub (Settings → Desk panels): left **Now** (clock, weather, Buienradar
  rain, the morning train, calendar, the day view, headlines), middle **Home** (the living room's
  lights, its air and the Christmas plugs, M17; the Apple devices, M20; Now Playing while music plays, otherwise a music
  card with favourite playlists, M18; since 2026-10-21 it rotates unless music plays or every light
  is off), right **House** (NAS, Money, Code, Jellyfin, backups, alerts). The screens
  beyond the basics are M20. Each panel rotates through its cards; a touch
  pauses its rotation for 60 seconds. An ERROR alert takes over all three until dismissed. Night
  hours: Now shows a dim clock, Home and House dim, Money is off.
- Firmware: one ESP-IDF + LVGL 9 build for all three; a panel only knows its name. It fetches
  its layout and data from `/api/desk/<name>` (every payload with `as_of` and `stale`; stale
  cards are dimmed with their age). Built in GitHub Actions, updated over Wi-Fi from the hub, no
  cloud. The Wi-Fi password is a build secret, never in the repo.
- Writes from a panel (mute, lights, music) use a per-panel device key created in the hub, since
  `same_origin_json` only protects browsers. Keys can be revoked in Settings. Built 2026-10-19 (decided
  2026-10-19: the hub hands the key over once, no pairing code): a board gets a key when it is
  given a panel; the hub hands it over in the board's next answer and then keeps only its
  SHA-256; the board keeps it in its own storage and sends it as a Bearer token. Changed
  2026-10-21 (a missed handover left boards with the wrong key, every tap a 401): the hub repeats
  the key in its answers until the board sends it back, with its polls or its first write, and
  keys that were handed over once but never confirmed are issued again. Taking the panel
  away or forgetting the board revokes it; Settings, Desk panels shows each key (none, on its
  way, in use) with New key and Revoke key. The first use: a tap on a headline saves it to Readeck
  (`POST /api/desk/save` with the article id; the hub looks up the link and remembers what was
  saved, so the bookmark stays filled; decided: a second tap does nothing).
- Heartbeat: the hub alerts when a panel has not polled for 10 minutes. Built 2026-10-19: the
  "Desk panels" alert rule (on by default, the minutes adjustable on the Alerts page) warns once
  when a board with a panel has not asked the hub for that long, and says when it is back;
  boards without a panel (on the bench) are left alone.
- Stand. Nothing ordered yet; first test the angles with three cheap phone stands.
  - Requirements: about 15° tilted back, the outer panels turned 12 to 15° in, 8 to 10 mm
    gaps, one row of about 30 cm below the monitor. Heavy enough not to slide or tip when
    the panels are touched (wood, a steel weight or a weighted print, rubber feet). Room
    behind each board for its components and the USB-C port, and a cable channel.
  - Before designing: measure one board (depth, mounting holes, USB-C position). Waveshare
    gives only the outline (86.5 × 86.5 mm, display 71.93 × 71.93 mm).
  - Options: a ready-made single-panel stand for this board on MakerWorld (print three; not
    checked for fit); a parametric OpenSCAD stand for all three, written in this repo
    (angles and gaps as parameters), printed by a friend, a print service or TU/e's maker
    facilities, possibly split in two for a small printer; the same design laser-cut as
    stacked plywood or acrylic (for example Snijlab), exported to 2D from the model; or an
    oak or walnut block (about 30 × 6 × 4.5 cm) with three angled pockets from a carpenter
    or a CNC router. Preferred: the OpenSCAD model, then print or laser-cut.
- Power. Nothing ordered yet. Each board takes 5 V, over USB-C or the 5 V and GND pins on its
  back header.
  - Preferred: one cable to the stand. A USB-C PD trigger board set to 5 V, or a 5 V 4 A
    supply, feeds a 5 V line inside the stand that powers each board through its header pins.
    Measure one board's draw at full brightness first (expected around 2 W, not verified)
    and size the supply with headroom for three.
  - Fallback: three short USB-C cables to a 3-port USB charger behind the monitor.
  - Not used: the Ethernet variant (ESP32-P4-86-Panel-ETH-2RO, 6 to 30 V); a wired network
    needs a switch on the desk and only suits a wall mount.
- Order of work: test one board on a phone stand and settle the angles, measure it, write the
  OpenSCAD model, choose print or laser-cut, then buy the power parts.
- The 720×1280 `/kiosk/` carousel retires once the panels run.
- Stand: none yet (2026-10-19); look into the 3D-print option once the screens are further.
- Arrived 2026-10-19. Decided 2026-10-19: the firmware lives in `panels/` in this repo; built in
  `espressif/idf:v5.5.6` (Docker, as CI will), flashed with esptool 5.6.0 over the UART USB-C
  port; ESP-IDF v5.5; the Wi-Fi details are a build secret (`panels/firmware/sdkconfig.secrets`,
  git-ignored; a GitHub Actions secret in CI). Pinned components: Waveshare's board package
  `waveshare/esp32_p4_wifi6_touch_lcd_4b` 3.0.1, LVGL 9.3.0, `esp_lvgl_adapter` 0.6.3,
  `esp_hosted` 2.12.11, `esp_wifi_remote` 1.6.3 (`dependencies.lock` committed).
  Bring-up 2026-10-19 on the first board (MAC e8:f6:0a:e4:42:c8): an ESP32-P4 **v1.3** (Waveshare's
  defaults assume v3.x; v1.x builds use 200 MHz PSRAM and do not run on v3.x chips). All three
  boards checked the same day: v1.3 with 32 MB flash and PSRAM (MACs e8:f6:0a:e4:42:c8, :ac and
  :b0), and the same factory image; display, GT911 touch and Wi-Fi through the
  factory C6 image work (the C6 reports ESP-Hosted 0.0.0 against 2.12 on the P4: works, but
  ESP-Hosted warns about possible RPC timeouts; update the C6 only if Wi-Fi proves unreliable).
  The factory flash is backed up per board in `~/panel-backups/` (read in 2 MB pieces: one long
  read breaks off with serial noise). `/api/desk/{now,home,house,test}` answers as a stub. On the
  real screen the hub's dark `#101014` looks grey (IPS glow): panel screens use true black and a
  lower default brightness (since 2026-10-19: full brightness, the owner's choice; one board's
  backlight stayed off at 40 %). Next: the angles and the board's depth and USB-C position, then the real `/api/desk` layouts and screens.
  Built 2026-10-19 (telling the boards apart; decided 2026-10-19: chosen in the hub's Settings,
  not config.yaml): every board runs the same build and asks `/api/desk/board/<MAC>?firmware=<commit>`
  every 30 s with the chip's own MAC (as written on its back). The hub keeps each board's last
  visit and firmware (`desk_board`) and answers with its panel's screens; Settings, Desk panels
  lists the boards (online when seen in the last two minutes) and assigns Now, Home, House or
  Test, one board per panel, or forgets a board. A board without a panel shows "Which panel is
  this?" with its MAC, a panel without screens yet says so; a change reaches the board within
  30 s, without a restart. `/api/desk/<name>` still answers by name.
  Built 2026-10-19 (updates over Wi-Fi; decided 2026-10-19: CI builds the firmware into the
  dashboard image, installs only between 04:00 and 05:00, no signed images, the hub being LAN
  only): CI builds `panels/firmware` without Wi-Fi details (the Docker Hub images are public)
  and versions it with git's hash of that folder, so only firmware changes reach the boards. The
  hub serves `/panels/firmware.json` and `/panels/firmware.bin`. A board saves the network from
  its one USB flash in its own storage, checks every 10 minutes, downloads a different version
  into PSRAM and then writes its other app slot, and restarts; the bootloader keeps the old slot
  until the new firmware has reached the hub, and rolls back after 5 minutes without it (tested
  on the bench). `panels/tools/update.py` installs at once over the serial console. Making the
  1.7 MB download work needed two ESP-Hosted settings for the C6's old factory image: packet
  buffers in internal RAM (DMA from PSRAM refused unaligned 66-byte TCP acknowledgements) and
  the default streaming receive (the C6 sends several packets in one 3 kB transfer).
  Added 2026-10-19 at the owner's request: "Update to <version>" per board in Settings, Desk
  panels, when its firmware is not the one the hub offers (the page reads `/panels/firmware.json`
  itself); the request goes out once with the board's next answer, which installs at once (on
  the bench: 54 s from the press to the new firmware kept). The night window stays for the rest.
- **Start-up screen** (planned 2026-10-19, at the owner's request): after a restart (power, an
  update) a board now shows the empty clock ("--:--", blank header) for the 10 to 20 seconds
  until Wi-Fi is up and the hub has answered. Instead: a calm start-up screen in the panels'
  style, true black with the quiet violet light, a small animation that moves while it waits
  (pulsing dots or a slow arc, kept small: full-screen animations run at about 6 fps here), and
  one line on what it is doing ("Connecting to Wi-Fi", "Asking the hub"), then the dip through
  black into the first screen. When it takes long, it says so plainly ("Can't reach the hub at
  192.168.1.10", "No Wi-Fi network saved on this board") with the board's MAC, so a problem is
  readable from the desk. Mockup first, checked on a real panel.
  Built 2026-10-19 (decided: pulsing dots, a problem shown after 30 s): three violet dots
  brighten one after another under "Connecting to Wi-Fi", then "Asking the hub"; after 30 s an
  amber dot and "Can't join the Wi-Fi", "Can't reach the hub" (with its address) or "The hub is
  not ready" (with its answer), and "No Wi-Fi network saved" at once. The MAC sits at the bottom.
  It is shown only until the hub's first answer: later outages keep the screens, marked stale.
- **Home panel frame and dimming** (built 2026-10-21): Home does not rotate. It is swiped left
  and right, shows dots for its screens, goes back to its first screen after a minute without a
  touch, and jumps to Now Playing when music starts. Its screens in order: Now Playing (while
  something plays), Lights, Laundry (while a machine runs or is done), Apple devices, Music. The
  hub's answer says `rotate` per panel and `dim` when every living room light is off (owner's
  request 2026-10-20); then all panels darken through a black layer over the screen, turned with
  the same dip through black as a screen change. Changed 2026-10-21 (owner's request): Home
  rotates like the other panels while nothing plays; while music plays it stays on Now Playing
  (even with the lights off); with nothing playing and every light off it lists only the light
  controls (`home_rules` in `app/desk.py`). A paused song counts as nothing playing. The
  backlight stays at full: one board's
  backlight went dark at 40 %, so lowering it is left to test together. LVGL allocates in PSRAM
  (`main/lvgl_memory.c`): with the C library's malloc its small objects took internal RAM, and
  with Home's five screens only 17 kB was left and the Wi-Fi buffers failed at start-up (now
  about 90 kB free).

**M17. Home control** (added 2026-10-09)
- The hub talks to the Hue Bridge's local CLIP v2 API with an application key (created once with
  the bridge's link button, kept in `.env`). No Hue cloud. The bridge's event stream keeps the
  hub's state live, so changes from the Home app, Siri or a switch show at once.
- Everything in the house is Hue (lights and smart plugs), so Apple Home follows on its own: it
  reads the same bridge. Non-Hue HomeKit devices would need Home Assistant; there are none now.
- The panel controls only the room the desk is in (decided 2026-10-10): the living room with its
  open kitchen. Its lights: 3 White Ambiance GU10 spots in the kitchen part (warm to cool white,
  no colour) and 2 white bulbs (brightness only). Other rooms are never controlled from the desk.
- Home panel, first card: a tile for the kitchen spots and one for the lamps (tap on/off, hold
  and drag for brightness), each glowing in the white it has now; five warm-to-cool swatches for
  the kitchen spots. (A scenes card was dropped on 2026-10-10: it would not be used.)
- Second card: **Air** in the living room: the temperature large, humidity, PM2.5, CO₂ as a ring
  (Fresh below 800 ppm, Getting stuffy to 1200, Open a window above) with the outside
  temperature from Buienradar beside it, and CO₂ over the last 8 hours. Designed 2026-10-21 (mockup
  in the session, approved): on the Home panel, the second card after the lights, the
  temperature large on the left with humidity and PM2.5 (µg/m³) below it and the sensor's own
  verdict small under PM2.5; on the right the CO₂ ring (400 to 2000 ppm, ticks at 800 and 1200,
  coloured green, amber or red by the words, the word under it); below, the CO₂ curve of the
  last 8 hours with dashed lines at 800 and 1200; the header "LIVING ROOM · AIR" and the
  outside temperature. Decided 2026-10-21: nothing extra above 1200 ppm (no jump to the card, no
  Telegram), the card just turns red in the rotation; in the hub, a card on Home beside Weather
  and Laundry. Built 2026-10-21 (hub, then panel): the hub's Air card (`AirCard`), and the
  Home panel's Air screen after the lights (`air_screen` in `app/desk_home.py`,
  `screen_air.c`; the CO₂ curve painted into a canvas). The panel font has no µ or ³, so the
  panel says "PM2.5 fine dust" where the hub says "µg/m³"; the clock font gained "," and "°"
  for the temperature. Needs a sensor; the ALPSTUGA (option 1) is
  ordered:
  1. **IKEA ALPSTUGA**, EUR 29.99 at IKEA NL: CO₂, PM2.5, temperature, humidity (no VOC).
     Matter over Thread, so it needs a Thread border router (an Apple TV 4K or HomePod mini in
     Apple Home is one) and then shows in Apple Home too. For the hub to read it, a Matter
     controller runs on the NAS (the open-source matter-server in Docker), added as a second
     controller from Apple Home. Cheapest, but the most moving parts, and reviews call its
     sensors noisier than dedicated monitors.
  2. **AirGradient ONE**, about EUR 290 at EU resellers (USD 230 direct): CO₂, PM, TVOC, NOx,
     temperature, humidity, open source, with a local HTTP API the collector reads directly
     over Wi-Fi. Simplest to connect and the most accurate.
  3. **Apollo AIR-1** (ESPHome), EUR 130 without CO₂ to EUR 208 with CO₂ and gas at Domadoo;
     EU distributor SlimHuisje.nl. Local ESPHome API.
  The Hue motion sensor only gives temperature. Recommended (2026-10-10): option 1, the
  ALPSTUGA. The house has two Apple TVs and several HomePods, which are Thread border routers
  already, so it joins Apple Home directly; the hub reads it through matter-server on the NAS
  (host network, IPv6 on the LAN). Ordered 2026-10-12; arrived 2026-10-21.
  Set up 2026-10-21: in Apple Home over Thread, then shared as a second Matter controller to the
  `matter` stack in nas-docker. Decided 2026-10-21: the Open Home Foundation's matter.js server
  (`ghcr.io/matter-js/matterjs-server:stable`), as python-matter-server is archived; same
  WebSocket API. The NAS needed `accept_ra_rt_info_max_plen = 64` on eth0 to take the Thread
  route from the Apple border routers, and a longer conntrack UDP timeout for the sleepy sensor
  (nas-docker README, Matter). Built 2026-10-21 (collector): `/api/air` from the Matter server
  every minute (`get_node`, read-only; `air` in config.yaml): temperature, humidity, CO₂,
  PM2.5, the sensor's own verdict, the CO₂ words, the outside temperature, and CO₂ every 5
  minutes for the last 8 hours. Decided 2026-10-21: no HomePod temperatures (Apple exposes
  them only inside the Home app).
- The Hue plugs are used for Christmas decorations: their switches only show in the season
  (dates set in Settings).
- No light strips for now (2026-10-10). If ever: Hue's own strip is the only one that also shows
  in Apple Home; cheaper Zigbee strips (Innr Flex Light Colour, about EUR 44 for 2 m and EUR 70
  for 4 m at Amazon.nl and GAMMA; Gledopto controllers plus any strip; Lidl Livarno when in
  stock) work with the Hue Bridge and this hub, but not in Apple Home or Hue Entertainment.
- A Lights page in the hub with the same controls.
  Decided 2026-10-14: a Lights page only (no Home card), under a new Home group in the menu; the
  living room only; live from the bridge's event stream; the Christmas plugs as a later step
  (none are paired on the bridge now). Mockup `docs/hub-lights-mockup.html`.
  Built 2026-10-14 (collector): `hue` in config.yaml (the bridge at its reserved address
  192.168.1.20, its id, the key from HUE_APPLICATION_KEY, the two groups by light name: Kitchen
  spots = Keuken 1 to 3, Hue ambiance, 2200 to 6500 K; Ceiling lamps = Plafondlamp Bank and Tafel,
  filament). The bridge's certificate must chain to Signify's roots (`hue_ca.pem`, from openHAB,
  checked against the bridge) and name the bridge id. A full read every minute, the event stream
  in between; `GET /api/lights`, `PUT /api/lights/{group}` (on, brightness 1 to 100, one of the
  five whites) and `POST /api/lights/room` (all on or off), both same-origin writes that answer
  with what the bridge then reports; only the configured lights are ever touched.
  Built 2026-10-14 (hub): a Lights page right under Home in the menu (on a phone under More):
  per group a tile that glows in its current white, the top as the on/off button, a brightness
  slider sent once it rests (300 ms), five whites for the spots, a chip per light (unreachable in
  amber), "All off" or "All on" for the room; it asks the hub every 2 s and shows the bridge's
  answer to each change; while the bridge is away the last known state with the controls off.
  Built 2026-10-21 (Home panel): the Lights screen, a tile per group glowing in its white (tap
  switches it, hold opens a brightness slider sent when released), the five whites for the
  kitchen spots and "Switch all off/on"; the panel writes with its device key
  (`POST /api/desk/lights/{group}` and `/api/desk/lights/room`) and draws the hub's answer at once.
  Removed 2026-12-14 (owner: never used): the Lights page in the hub (its old addresses open
  Music), the palette's Lights on and off, and the panels' Lights screen with
  `/api/desk/lights/*`. The Hue source, `/api/lights`, the MCP light tools and Ask's light
  proposals stay, and so does the panels' `dim` while every living room light is off.
- A new deliberate write (decided 2026-10-09): lights, plugs and scenes on the Hue Bridge.

**M18. Music** (added 2026-10-09)
- Spotify Web API with the owner's Premium account: a developer app in development mode (owner
  must keep Premium; up to 5 users). Logged in once through the hub; the redirect URI is the
  hub's Tailscale HTTPS address. The refresh token stays on the NAS.
- Shows what plays on any device on the account (phone, Mac, speakers, AirPlay from the phone),
  podcasts included. Polled every 3 seconds while playing, slower when idle; the panel moves the
  progress bar between polls. Album art is fetched by the hub, so panels never contact Spotify.
- When nothing plays, Home's last card is Music: four favourite playlists as a list of rows with
  small covers and a play button, to start from the desk on the last used device (tap the device
  to change it), and what played last with its cover (the large cover tiles were too busy with
  real covers, 2026-10-22).
- Now Playing on the Home panel (moved from Now, 2026-10-10; redesigned 2026-10-12): the cover
  with a record sliding out behind it that spins while music plays (the album art as its label),
  an equaliser that moves with playback, a progress line with a glowing thumb and a play button
  lit in the album's colour, on a blurred art background;
  title, artist, progress, previous / play-pause / next, volume, and the device name (tap to
  move playback). When music starts it becomes Home's first card and the panel shows it; while
  it plays Home does not rotate, so it stays there until you swipe to the lights. Two minutes after a pause the
  card goes and the lights are back.
- A new deliberate write (decided 2026-10-09): Spotify playback control.
  Decided 2026-10-18: a Music page under Home and Lights, and a Now Playing card on Home while
  something plays (gone two minutes after a pause); four favourites chosen in Settings → Music;
  Spotify asked only while someone looks (at most every 2 s, nothing kept about what played);
  PKCE sign-in with only the Client ID (SPOTIFY_CLIENT_ID), the refresh token in the hub's
  database. A favourite starts on the device that is already playing, otherwise on the living
  room Apple TV, which the hub wakes and opens Spotify on when Spotify does not list it (pyatv
  Companion, a one-time PIN pairing). HomePods are not Spotify Connect devices: AirPlay to them
  shows as the phone or Mac it comes from. Mockup `docs/hub-music-mockup.html`.
  Built 2026-10-18 (collector): `/api/music` (what plays with its cover and main colour, the
  devices, the favourites, what played last), `/api/music/login` and `/callback` (PKCE),
  controls (play, pause, next, previous, volume, transfer), playlists and favourites, covers
  through the hub as 300 px WebP (only Spotify's image hosts); writes same-origin only; a failing
  Spotify serves the last answer stale.
  Built 2026-10-18 (Apple TV wake): `music.wake` in config.yaml (the living room Apple TV's
  address, Companion credentials from APPLE_TV_LIVING_ROOM_COMPANION after a one-time PIN
  pairing). When a favourite should start there and Spotify does not list it, the hub switches it
  on and opens the Spotify app (`com.spotify.client`), then waits up to 15 s for Spotify to list
  it. Nothing else is sent to the TV.
  Built 2026-10-19 (hub): a Music page right under Lights (Now Playing with the record and the
  cover's colour, play, pause, previous, next and volume, the Spotify devices to move playback to,
  the four favourites), a Now Playing card on Home after Today while something plays (asks every
  5 s, gone two minutes after a pause), and Settings → Music (connect or disconnect, tick four
  favourites in order). Spotify names every Apple TV "Apple TV": the hub learns the living
  room's id while it is the only one listed, and shows it as "Apple TV Living Room".
  Built 2026-10-21 (Home panel): Now Playing (the cover on its record in the cover's colour, the
  device, a progress bar moved on between answers, previous, play-pause and next) first while
  something plays, and Music last (the four favourites as rows with small covers, a tap starts
  one, and what played last; rows since 2026-10-22). Covers come from the hub as small baseline JPEGs (`/api/desk/cover/{key}/{size}`)
  made from the WebPs it stored; the panel writes through `POST /api/desk/music/{action}` and
  `/api/desk/music/favourite/{n}` with its device key.

**M19. Desk PC power** (parked 2026-10-10)
- Left out for now (decided 2026-10-10): there is no ready-made option that works locally out of
  the box, and the owner does not want to build one. The research is kept under Open items, in
  case a ready-made product turns up.

**M20. Panel screens** (added 2026-10-10)
- **Your train** (Now, weekday mornings): the owner takes the direct 07:16 from Leiden
  Centraal to Rotterdam Centraal every weekday. The collector follows that departure with
  the NS API (free key from the NS API portal, in `.env`) from about 06:00 until it leaves:
  cancelled, delayed, platform change, disruptions on the route. Decided 2026-10-10: every
  weekday; Telegram only for problems (no "on time" message); these messages skip quiet hours.
  The card must not read as a clock: the time sits in a labelled "Departure" box, the status
  (On time, 6 min late, Cancelled) is the large line, then "Leaves in 34 min from platform 3",
  or the next direct train when it is cancelled.
  Decided 2026-10-13: also checked the evening before each weekday (20:00 and 22:00), so a
  cancellation is known in time to set an earlier alarm; Telegram only for problems, and a
  problem sent in the evening is not sent again in the morning. In the hub: a card on Home on
  weekday mornings until the train has left, and in the evening only when tomorrow's train has a
  problem (mockup `docs/hub-train-mockup.html`). Built 2026-10-14 (collector): `/api/train` from
  NS's trips, journey (the stations it passes, for matching disruptions: a disruption counts when
  its stretch covers two or more of them) and disruptions; a `train` alert rule (late from 3 min
  and again at 10, 15, 20, 30, 45, 60; cancelled with the next direct train; skipped stops; a
  track change; works or a disruption on the route), routed as its own category "Your train".
  Built 2026-10-19 (panel): the Now panel's train screen, between the clock and the day view,
  shown exactly when Home shows the card. As in the panel mockup: the departure in a labelled box
  (struck through when it does not run, the new time beside the old one when late), the status
  large in green, amber or red, "Leaves in 34 min from platform 3" with the platform as a pill
  (amber, the old one struck through, when it changed), a ring emptying over the last hour in the
  status colour with its light behind it, and the route with its times; when cancelled, the next
  direct train; the evening before, tomorrow's problem and the works on the route. The hub words
  everything (`app/desk_train.py`, kept to the Latin-1 the panel fonts hold); the panel counts
  the minutes down on its own clock.
- **Clock and Your day** (Now, redesigned 2026-10-12): the clock sits inside a ring of the next
  two hours of Buienradar rain in 5-minute segments, starting at the top at now and going round
  clockwise, segment length by intensity, with "Rain 07:11 to 07:56, peak 2,8 mm/u" below. The
  day view lays the sun's arc over a sky band that runs from night through dawn, day and dusk,
  above the temperature curve and the chance of rain.
  Built 2026-10-12 (hub): Home's weather card shows the rain ring around the temperature and the
  sun's arc (`RainRing`, `SunArc`); the hub has no clock of its own.
  Built 2026-10-19 (panel, the first screen): `/api/desk/now` carries the hub's time (epoch and
  the Amsterdam offset; decided 2026-10-19: the panels take their clock from the hub and never
  contact the internet, as neither the router nor the NAS serves NTP) and the clock screen's
  values (place, date, temperature and Buienradar's Dutch description as on Home, 24 rain values,
  the rain sentence worded as on Home). The firmware draws the ring with LVGL arcs (colour by
  intensity, as LVGL arcs take no gradient) around the time in Instrument Sans (decided
  2026-10-19: bitmap fonts converted once from Google's OFL TTF, `panels/firmware/fonts`). The
  C6's old ESP-Hosted image dropped the SDIO link on a few-kB answer: plain receive mode at
  20 MHz is stable. `panels/tools/shot.py` takes exact screenshots over the serial console.
  Refined 2026-10-19 at the owner's request: the sky light from the top in the colour of the time
  of day (night deep blue, dawn rose, day violet, dusk warm: the Home glow's colours, stronger), a
  soft violet glow behind the time, the header in small spaced capitals, the temperature in white
  beside the softer description. The display runs in 24-bit colour (RGB888): in 16-bit the soft
  glows showed visible bands. The console runs at 921600 baud for the larger screenshots.
  Redesigned 2026-10-21 at the owner's request (the dry ring read as a spinner, the bottom was
  empty, the light ignored the weather, the words were half Dutch): no ring; on a dry day the time,
  the weather in English and "Dry until at least 12:01" sit together in the middle; when rain is
  due, the time moves up and the next two hours stand as bars along the bottom (now, +1 h, +2 h),
  with "Rain from 10:31, about 35 min" above them. The header shows the date and the next sunset
  or sunrise; the light from the top takes the hub's colour for the sky outside, from the sun
  times and the weather (`app/desk_clock.py`). Buienradar is credited on Home, not on the panel.
  Built 2026-10-19 (panel, the second screen): the day view from Open-Meteo (decided 2026-10-19:
  free, no key, open data under CC BY 4.0, credited on the screen; only the weather block's
  coordinates are sent), fetched every 30 minutes for today and tomorrow. `/api/desk/now` carries
  it ready to draw: today from 06:00 to midnight, tomorrow from 20:00, a two-part sentence (rain
  likely from 50 %, a chance of showers from 30 %, else the warmest hour), high and low, sunrise
  and sunset. The panel turns between the clock and the day view every 15 seconds (10 at first;
  longer at the owner's request, to read it); a touch holds the screen for a minute. The chart is drawn once per answer into a canvas: drawn
  live, LVGL repeated hundreds of shapes for every strip of every frame and stalled.
  Changed 2026-10-19 at the owner's request: the panels show their picture a quarter turn to the
  right, so the USB ports sit at the top in the printed cases (touch turned with it); the turn
  between screens dips through black with the backlight instead of a crossfade (decided
  2026-10-19: the crossfade ran at about 6 frames a second, as LVGL redrew and blended both
  whole screens per frame; the backlight dims in hardware, smoothly).
- **Laundry** (Home, added 2026-10-12): the washer and dryer (ConnectLife app) as two portholes:
  water turning inside while a machine runs, a ring counting down, the program and when it will
  be ready; a finished machine glows green with "Take it out". No Telegram message (decided
  2026-10-12): the ConnectLife app already notifies; the card is for a glance now and then. Source: ConnectLife has no local API, only its cloud. The open-source `connectlife`
  Python library (used by the connectlife-ha integration) logs in with the app account; the
  collector polls it about once a minute, read-only, with the account in `.env`. It is
  unofficial and can break when ConnectLife changes its API or terms. Decided 2026-10-12: both machines
  are Hisense; the card only shows while a machine runs or is done (then it is gone until the
  next run, after the door has been opened if ConnectLife reports it, otherwise after a tap on
  "Taken out" or two hours). The models are a WF5S1043BW washer (ConnectLife calls it WFSE1114) and a DH3S802BW2 dryer. They
  are not in connectlife-ha's device list, but their siblings are, with the same device type
  codes: the WF5S1045BW washer (type 025) and the DH3S802BW3 dryer (type 030). So support is
  likely; the property mapping may need the two models added. ConnectLife also publishes its own Home Assistant plugin for Hisense
  appliances (Connectlife-LLC/HomeAssistantPlugin), a second reference for the API.
  Built 2026-10-14 (collector and hub). The `connectlife` library is GPL-3.0 and the collector
  image on Docker Hub is public, so the hub has a small client of its own instead (decided
  2026-10-14), written from the MIT-licensed bilan/connectlife-api-connector with the standard
  library: Gigya login, an OAuth token renewed with its refresh token, and the gateway's status call signed with
  ConnectLife's RSA public key (PKCS#1 v1.5, done by hand). The hub logs in with an account of its
  own (CONNECTLIFE_USERNAME/PASSWORD; the owner signs in with Apple) that the machines are shared
  with. Meanings per type from the community mappings: dryer 030 with program names, washer 025
  with statuses and error codes (its program names once it is shared). A machine that stops
  running stays done until its door opens, or two hours. `/api/laundry`; a Laundry card on Home
  after Today (mockup `docs/hub-laundry-mockup.html`). The app's built-in identifiers in the
  client are marked `gitleaks:allow` and listed in `.gitleaksignore`.
  The washer was shared with the hub account on 2026-10-14. Its program numbers do not follow
  the dial, so their names are learnt one wash at a time (9 is Cotton); an unknown one shows as
  "Program 6".
  From 2026-10-16 Gigya refused every login with 403048 ("Api rate limit exceeded") and the card
  stayed hidden on stale data. Fixed 2026-10-19: the login no longer sends the gmid copied from
  the reference (shared by every copy of it), the access token is renewed with the OAuth refresh
  token, and the tokens and the login pause are kept in SQLite (`connectlife_auth`), so a restart
  does not log in again.
  Built 2026-10-21 (Home panel): a Laundry screen while a machine runs or is done: two portholes
  with a ring for the program's progress, water in the door, the minutes left (a check once
  done), the program and "Ready at" or "Take it out", and a headline pill.
- **Calendar** (Now): today's events only. Design (2026-10-10): the next event large with a ring
  counting down to it in its calendar's colour, the day from 07:00 to 23:00 as a ribbon of
  coloured blocks with a glowing now line, then the later events. Read-only, no
  reminders, no bin days. Decided 2026-10-10: CalDAV to `caldav.icloud.com` with an
  app-specific password from the Apple account page, kept in `.env` (it also opens iCloud mail
  and contacts, so NAS-only, revocable any time). All calendars are in Apple Calendar. Settings
  → Desk panels lists them with their colours and a switch each, so some never show; events
  from the chosen ones show with their full titles.
  Built 2026-10-14 (collector and hub): `/api/calendar` every 5 minutes; iCloud's own calendars
  over CalDAV (a REPORT for today), the subscribed ones (GEWIS, Runna, Bartender Shifts, the
  Harry List feeds, the holidays) from their own .ics feeds at most every 15 minutes, without the
  iCloud login; repeating events unfolded with icalendar and recurring-ical-events (decided
  2026-10-14). Subscription addresses stay in memory only, never logged or served; event titles
  never logged. A Today card first on Home and a Calendars section in Settings with a switch per
  calendar (mockup `docs/hub-calendar-mockup.html`).
  Built 2026-10-19 (panel): the Now panel's calendar screen, after the train in the rotation and
  shown on a day with events, as in the panel mockup: the event under way ("Now · Work", minutes
  left) or the next one ("Next · Hubble", minutes to go) large, its ring and light in its
  calendar's colour; the all-day events as chips; the day from 07:00 to 23:00 as a ribbon with
  the now line (past events faded); then the later events, or "Nothing more today". The hub sends
  the events ready to draw (`app/desk_agenda.py`; an event from an earlier day starts at
  midnight; names kept to Latin-1, an emoji is left out), the panel picks now or next on its own
  clock. Building it ran the board out of internal RAM at start-up (ESP-Hosted's packet pools
  live there since the update fix): the screens' data now sits in PSRAM, and the panel logs the
  internal RAM left at start-up (about 100 kB).
- **Headlines** (Now): the top stories from the News reader (M6): the lead story full-bleed over
  its image (proxied by the hub) with the source as a badge, then two more with thumbnails; tap
  one to save it to Readeck, and its bookmark fills.
  Built 2026-10-14 (collector and hub). Decided 2026-10-14: the newest story of each news group,
  the lead the newest with a picture big enough; at the top of News. The feed job keeps each
  article's feed image and a short summary; a `headlines` job every 5 minutes picks the three
  and fetches each picture once (the feed's, else the page's og:image; NU.nl's feed squares are
  asked for at 1280 px, its pages sit behind DPG's consent wall), through the reader's guarded
  client, stored with Pillow as WebP (a 900 px lead and a 240 px square). `/api/news/headlines`
  and `/api/news/headlines/{id}/image/lead|thumb`, which serve only those stored copies (mockup
  `docs/hub-headlines-mockup.html`).
  Built 2026-10-19 (panel; decided 2026-10-19: JPEGs from the hub, saving from the panel comes
  with the device keys): the Now panel's headlines screen, last in the rotation, as in the panel
  mockup: the lead story over its picture with a soft fade, its source as a badge and its age,
  then two more with square thumbnails (a violet tile when a story has none); the bookmarks are
  outlines until the panels can save. `/api/desk/picture/<id>/lead|thumb` serves panel-sized
  baseline JPEGs (640 x 320 and 112 x 112, multiples of 16) made with Pillow from the stored
  WebP copies only; the panel fetches a picture only when a story changes and decodes it with
  the ESP32-P4's JPEG engine into PSRAM.
- **Code** (House): 16 weeks of commit activity as a grid, then the CI state of the default
  branches and running pull requests from the Repos data (M9); a failing build stands out.
  Built 2026-10-14 (collector and hub): the Repos query also reads each default branch's latest
  commit (first line, time, checks) and the five open pull requests updated last with their
  checks, and your GitHub contribution calendar for 16 weeks from a Monday (`github.contributions`
  in config.yaml, the same numbers as the profile, private contributions counted). Decided
  2026-10-14: the builds and pull requests of your and Hubble's repos only, not GEWIS. In the hub
  a Code card at the top of the Repos page (mockup `docs/hub-code-mockup.html`).
  Changed 2026-10-21: on the House panel the Code screen keeps only the commit grid; the builds
  move to the Pipelines card (M21).
  Built 2026-10-21 (hub and panel), as chosen from two mockups: the grid of 16 weeks, Monday at the
  top, today outlined, and each week's total as a bar under its column; then "this week 125",
  the streak and the busiest weekday (`app/desk_code.py`, `screen_code.c`; the grid painted into
  a canvas). On House it follows the pipelines card; a running pipeline hides it.
- **Media** (House; refocused 2026-10-12): not what is being watched (the owner knows), but what
  needs attention: what is downloading (poster, episode or movie, size, an animated progress bar,
  percentage and time left, from the Sonarr and Radarr queues and the download clients) and
  missing episodes (aired but not downloaded, from Sonarr's wanted list, with how long ago and
  whether it is still searching), plus the next episode to air. Posters are fetched and resized
  by the hub. Shares its data with the backlog's richer Jellyfin overview in the hub.
  Built 2026-10-14 (collector and hub): `/api/media` every minute from Sonarr's and Radarr's
  queues, Sonarr's wanted list and its calendar for the coming week, with the keys the service
  tiles already use; one app down leaves the other's part. Posters through the hub
  (`/api/media/posters/…`, the apps' own 250-pixel versions, only for items in the current
  answer). In the hub a Media page under House (mockup `docs/hub-media-mockup.html`).
  Decided 2026-10-22: the panel shows the posters, as small baseline JPEGs from the hub
  (`/api/desk/poster/{source}/{id}`, 96 by 144). Built 2026-10-22 (hub `desk_media.py`, panel
  `screen_media.c`), in House's turn before Backups: up to two downloads with poster, progress
  and time left (or what holds them up, in amber), the missing episodes, and the next to air.
  Not yet confirmed by the owner: with nothing downloading or missing the screen stays in the
  turn as "Up to date" with the week ahead, rather than leaving it.
- **Top movers** (House, Money; redesigned 2026-10-12): a heat map of the holdings, each tile
  sized by its share of the portfolio and tinted green or red by today's move, with the ticker,
  the change and the name (type scales with the tile; the name is left out on the smallest);
  the S&P 500, Nasdaq 100 and AEX below.
  Built 2026-10-12 (hub): "Today's movers" on the Portfolio page, from the holdings' weights and
  day moves the collector already serves; on a phone the holdings under 3% share one "N others"
  tile. The indices are the Markets card beside it (mockup `docs/hub-portfolio-mockup.html`).
  Built 2026-10-22 (panel, the heat map kept after comparing it with ranked bars): hub
  `desk_movers.py` lays the tiles out (the hub's squarify) and the panel draws them
  (`screen_movers.c`), after Services in House's turn; holdings under 2% share one tile ("+3"
  where "3 others" does not fit), and the changes use a plain hyphen, as the panel fonts stop
  at Latin-1.
  Replaced 2026-11-06 by **Stock** (the owner did not find the heat map useful): one holding's
  last five trading days, half-hourly from Yahoo's chart endpoint (`app/portfolio/weeks.py`,
  every 15 minutes, one request per holding Yahoo can price), as a large glowing line with a
  dashed line at the close before the week, the trading days apart, the high and the low, and a
  ripple on the latest price; its ticker, name, price and week change, and today and your gain
  in the pills, in percentages only on the panel. The hub sends every holding's week
  (`desk_stock.py`, at most 12, 72 points each) and the panel draws one at random each time the
  screen comes round, equal chances, never the same twice running (`screen_stock.c`), so it
  never changes while shown. On the Portfolio page the "This week" card does the same, a random
  holding each visit with a shuffle for another (`/api/portfolio/weeks`).
- **My sites** (House, added 2026-10-10): the owner's own sites: example.com,
  aoc.example.com, hubble.cafe, meteor.cafe, admin.hubble.cafe, harry.hubble.cafe and
  harry-admin.hubble.cafe. The list is grouped Personal and Hubble with short names (aoc, admin,
  harry, harry-admin); only a percentage below 100% is shown.
  Design: one ring per site, split into 30 day-segments from 30 days ago round to today; healthy
  days a quiet green, a blip amber and an outage red with a soft glow, so incidents stand out;
  the count of sites up in the centre and a list with each site's uptime beside it.
  Source (decided 2026-10-10): Uptime Kuma, already running, with an HTTP monitor per site and a
  second status page that the collector reads. Kuma already sends a Telegram message through the
  hub when a site goes down. The collector keeps its own daily up, blip or down record per site
  in SQLite from Kuma's heartbeats, so the 30 days do not depend on how much history Kuma's
  status page returns. These checks run on the NAS, so they cannot report the NAS itself being
  down (see the Hetzner VPS open item).
  Built 2026-10-14 (collector and hub): Kuma's status page `sites` (groups Personal and Hubble,
  Kuma's own monitor names) read every minute; the time between heartbeats is added per site to
  its local day as up or down seconds (`site_day`), a day with more than 5 minutes down is an
  outage, less a blip; `/api/sites`. In the hub a My sites section on Services above Outside
  services (mockup `docs/hub-sites-mockup.html`), and the Home status strip counts a site that is
  down. Kuma's status pages are public through status.example.com.
  Panel design changed 2026-10-21 (the owner's choice from three mocks): tiles instead of the
  rings, two columns, one per site with Kuma's name (renamed there to the short names), its
  response time, the 30-day uptime only below 100%, and its 30 days as a small strip, days
  without a record faint; a site that is down turns its tile red with how long, and the header
  says how many are down. It only turns with House, no takeover: Kuma's Telegram message
  already warns. Built 2026-10-21 (hub `desk_sites.py`, panel
  `screen_sites.c`), after Code in House's turn; at most eight tiles.
- **Services** (House, added 2026-10-10): only outside services something here depends on
  (kept short on purpose, 2026-10-10): GitHub (code, CI, image builds, the mirror), Cloudflare
  (DNS and the tunnel for the public sites), Docker Hub (the hub's images and Watchtower's pulls),
  Tailscale (remote access, the exposure scan), Hetzner (the Storage Box backups and the Docker
  server the Hubble sites run on), TransIP (DNS for the Hubble sites) and Proton (mail). Not listed: Spotify, Telegram and iCloud, whose own cards go stale when they fail. Read from their public status pages (most use Statuspage's `/api/v2/summary.json`),
  every 5 minutes by the collector, never by the panels. Decided 2026-10-12: only the components
  the house uses count (Cloudflare's headline status nearly always reports a far-away colo),
  listed in config.yaml; Hetzner has no API, so the collector reads the data its status page
  embeds, and counts only the Storage Box, Cloud Server and the German locations; TransIP's
  TransNOC is plain HTML and counts as fine only while it says all services are available;
  maintenance shows only while it runs; an incident sends a Telegram warning when it starts and
  when it is resolved. Served at `/api/outside-services`, with a Home tile and a section on the
  Services page in the hub. Each service shows its own logo (Simple
  Icons, CC0, bundled with the hub and converted for the panels, never loaded from a CDN; TransIP
  has none there, so it gets a letter tile), on a dark glass tile with a glow in its brand colour.
  When all is well: the services as a ring around a glowing check. During an incident: a card with the service, its state
  and how long it has run, the incident's timeline (Investigating, Identified, Resolved) and a
  softly pulsing halo; the other services as a row of small icons below.
  Built 2026-10-12 (collector and hub): `/api/outside-services`, an `outside_services` alert rule, the
  Home tile and the Outside services section on Services (mockup `docs/hub-services-mockup.html`).
  Built 2026-10-22 (panel, the ring kept after comparing it with tiles and a list): hub
  `desk_services.py`, panel `screen_services.c`, after My sites in House's turn and no takeover
  (Telegram already warns). During an incident the card shows the worst service's worst
  incident with its last three steps; the logos are converted for the panel from the hub's
  bundled Simple Icons by `panels/firmware/images/make-logos.py`.
- **Apple devices** (Home, moved from House 2026-10-10): the two Apple TVs and the HomePods,
  each with whether it is online, and what it plays. Design (2026-10-12): a lit floor plan;
  rooms are outlined zones, and a room where something plays glows in that colour; each device
  is a luminous orb with a halo, playing ones sending out ripples; small pulses of light travel
  along the Thread mesh between them, and a link to an offline device turns into a broken amber
  line with the device dashed in amber; the air sensor sits on the mesh. Below the plan a
  now-playing bar with a thumbnail, the title, the room and a moving equaliser. Room positions are set once in Settings.
  The devices (2026-10-10): living room, an Apple TV and two big HomePods as a stereo pair (shown
  as one group with the TV, as they play its sound); bedroom, an Apple TV and a HomePod mini;
  bathroom, a HomePod mini. To check when building: which are Thread border routers (the
  HomePod mini and HomePod 2nd generation are; the Apple TV 4K Wi-Fi-only 64 GB model and the
  first HomePod are not). Possible locally: every device announces itself on
  the LAN over Bonjour (mDNS), so the hub sees which are online; Thread border routers announce
  `_meshcop._udp`, so it can show whether Thread (which the air sensor needs) is up; pyatv
  (open source) reads what an Apple TV plays after a one-time pairing, and HomePods report
  what they play over AirPlay. Not possible: firmware updates, which device is the active home
  hub, or anything else inside Apple Home. Bonjour is multicast, so the collector needs the
  host network or a small host-network helper; the collector container is on a bridge network
  today. Device names to fill in; the mockup uses examples. An Apple TV or HomePod going
  offline for 10 minutes is a warning.
  Researched 2026-10-14: the living room has an Apple TV 4K (3rd gen) and two HomePods (2nd gen),
  the bedroom an Apple TV 4K (3rd gen, the Wi-Fi-only model, no Thread) and a HomePod mini, the
  bathroom a HomePod mini; the other five are Thread border routers on one network. Every device
  answers unicast DNS-SD at its address (reserved on the router since 2026-10-14), so the
  collector stays on its bridge network. pyatv reads what HomePods play without pairing (the
  living room pair reports its Apple TV); an Apple TV needs AirPlay credentials. Decided
  2026-10-14: pyatv (MIT) in the collector, pinned to 0.18.x as its unicast helper is internal;
  pair the Bedroom Apple TV once; a card on Home (mockup `docs/hub-apple-mockup.html`); the hub
  draws the border routers as one Thread network, not the radio links it cannot see.
  Built 2026-10-14 (collector): `apple` in config.yaml (rooms, names, addresses), read every
  minute; `/api/apple` (per room the devices online or offline since when, their kind, Thread
  state, and what plays) and `/api/apple/artwork/{room}` (fetched once per item, stored as a
  200 px WebP).
  Built 2026-10-14 (hub): an Apple devices card on Home after Laundry: the rooms laid out from
  config.yaml (the first across the top, the others below by their number of devices), each
  device an orb, the room glowing while something plays (ripples from its HomePods, and its
  Apple TV for video), the border routers joined as one Thread network with lines that stop at
  the orbs, an offline device dashed in amber; "N of M online", the Thread count, and a bar per
  room with what plays.
  Built 2026-10-14 (alerts): an `apple_offline` rule warns in the NAS chat when an Apple TV or
  HomePod has not answered for 10 minutes (editable in Alerts → Hub rules, the wording in
  Settings → Messages), and says when it is back; a stale answer never resolves it.
  Built 2026-10-21 (Home panel): an Apple devices screen, the rooms as a plan (the first room
  the left half), each device an orb with its kind (TV, HomePod, mini), amber when offline, the
  room glowing while something plays, "All online" or "N offline", and what plays in a bar below.
  Not yet: the Thread lines and the ripples. Built 2026-10-23 (hub `router`, `thread_ok`, `plays`
  per device; panel): the mesh as on the hub's card (a chain per room, rooms joined where their
  routers are nearest, the last back to the first), gentle curves drawn once into a canvas with
  a pulse running along each link, dashed amber to a device offline or without Thread; two rings
  rippling from each orb that plays; orbs 88 px (were 76). Neighbours in one room are joined by
  an arch over them (side by side the link left only a dot); links between rooms always bend
  downwards, clear of the rooms' names; the lines are solid colours mixed beforehand, as part
  opacity beaded at the segments' ends.
- **NAS, Backups, Alerts and the train**, redesigned again 2026-10-10 to be desk pieces:
  - NAS: an instrument-style arc gauge for the fullest volume (ticks, a glow, a red mark where
    it would alert), its size and runway below, then tiles for CPU and memory with live
    sparklines and one for the disks (a glowing dot per disk) and the UPS.
  - Backups: a verified seal with last night's time, duration and size and the last verified
    restore, a NAS to Hetzner (encrypted) line with a gentle moving light, and the last 30 nights
    as bars (a slow night in amber, last night bright).
  - Alerts: an open alert gets a large pulsing icon, the severity, a big title, how long it has
    been open and when Telegram was told, and a bar with the warning and error thresholds; All
    quiet gets slow ripples round a check, how long it has been quiet and a dot per day of the
    week (amber on days that had an alert).
    Decided 2026-10-22: only warnings and errors count (info messages need nobody); no Mute 1h
    button for now; an ERROR takes over all three panels until dismissed on one of them, for all
    three, until that incident resolves (a new error takes over again), in quiet hours too. Built
    2026-10-22 (hub, `desk_alerts.py`): the Alerts screen last in House's turn (the worst open
    alert with its severity, title, first lines and how long it has been open, up to three more
    below; or All quiet, how long nothing has needed you and this week's days), a `takeover` in
    every panel's answer (the newest open error not dismissed), and
    `POST /api/desk/alerts/dismiss` with the board's key (`dismissed_at` on the incident).
    NAS and Backups decided 2026-10-22: NAS first in House's turn and Backups just before Alerts;
    the NAS sparklines span the last 24 hours; the Backups bars are how long each night took (a
    slow night over 1.5 times the usual amber, a failed one red); both pills count the open alerts
    of their rules (NAS: disk space, SMART, containers; Backups: missing backups, Storage Box), so
    the panel and Telegram agree. Built 2026-10-22 (hub, `desk_nas.py`, `desk_backups.py`): the
    fullest pool with the disk-space rule's threshold as its mark and its runway when there is
    one, CPU and memory with 24 points each, the disks' SMART and the UPS; last run's start, how
    long it took and what it copied ("Today", "Last night", "Yesterday" or the date), the last
    restore check, the Storage Box and one bar per night.
    Built 2026-10-22 (panel): NAS (`screen_nas.c`: the gauge, its ticks and the alert mark, and
    the sparklines drawn once per answer into canvases) and Backups (`screen_backups.c`: the seal
    and the night bars in canvases, one light moving along the NAS to Hetzner line, chosen
    2026-10-22).
    Built 2026-10-22 (panel): the Alerts screen (`screen_alerts.c`: the icon pulsing in the
    alert's colour, or ripples round a green check and the week's dots) and the takeover
    (`takeover.c`, on LVGL's top layer above the dark layer; the rotation and the dips stand still
    under it; Dismiss hides it at once and the hub clears it for the other panels).
  - Train: the departure box and the status word, a ring counting down to departure (or the
    next train when cancelled), and the route with its stops and times (Leiden Centraal,
    Den Haag HS, Delft, Rotterdam Centraal); a delay moves the times.
    The mockup's stop times are examples; the real ones come from the NS API.
- **Scenes, Portfolio and Alerts** (redesigned 2026-10-10): each scene tile is lit in the colours
  of its lights, with a dot per light and the active scene marked; Portfolio has a day, week,
  month and year switch, its line green or red with the change for that period, and since
  2026-10-12 the chart runs edge to edge with a glowing line and the period's high; Alerts shows a
  calm "All quiet" with a check when nothing is open, instead of an empty list.
  Money on the House panel, decided 2026-10-23: percentages only (the desk is visible to
  visitors; no euro amounts reach the panel and the chart's points are scaled to 0..1000); periods
  1W, 1M, 1Y and All, switched on the panel itself (no write); no day chart (Ghostfolio gives the
  hub no intraday history), today's change in the pill instead. As on the Portfolio page a
  period's gain leaves deposits out: the line is value minus invested, its percentage that gain
  over the start value plus what was added. Built 2026-10-23 (hub `desk_money.py`, panel
  `screen_money.c`), after Tailnet in House's turn.
- No ambient mode (dropped 2026-10-10): the panels always show these screens; an idle art mode
  would defeat their purpose.
- Each screen follows the design bar in M16 and is checked on a real panel.

**M21. Pipelines** (added 2026-10-21)
- A House screen for the GitHub Actions runs of home_kiosk, community-cafe and harry-list (set in
  config.yaml), read with the hub's existing read-only tokens (Actions: read).
- Decided 2026-10-21: a run on the default branch takes over House, its rotation paused, as a job
  graph like GitHub's run view: one card per job (status icon, name, time, a thin progress line
  from the job's usual length), lines joining the jobs as their `needs` do (home_kiosk: lint,
  test, web, e2e and panels into image), and below it the time so far, "about 3 min left" from
  recent runs, and the commit. Runs on other branches and pull requests do not take over.
- When a run ends, its result stays for 5 minutes, success and failure alike (green "Shipped",
  red "Failed, nothing shipped" with the failing job), then House rotates again. Two runs at once
  take turns every 15 seconds, marked "1 of 2".
- When nothing runs, a quiet card in the House rotation: each repo with its last result and its
  last ten runs on the default branch as bars (height the run time, red for a failure).
- The graph follows each workflow's own jobs, so the other repos' pipelines draw as they are.
  Decided 2026-10-21: the repos are `PimVanLeeuwen/home_kiosk` (collector.yml),
  `Hubble-Community-Cafe/community-cafe-web` (ci.yml) and `Hubble-Community-Cafe/the-harry-list`
  (ci.yml); only that main CI workflow, only when a push to the default branch started it (no
  nightly scans, Security or Dependabot runs). Columns follow `needs` from the workflow file at
  the run's commit (the jobs API has no edges); a matrix job is one card with ×N and a combined
  state, skipped jobs are left out, and names drop their matrix part and wrap to two lines. A run
  waiting at an approval gate (community-cafe-web's "Await publish approval") shows the gate in
  amber for 5 minutes, then House rotates again with the card saying "waiting for approval", and
  the run takes over again once approved. Built 2026-10-21 (collector): `/api/pipelines` (removed 2026-11-16, no client)
  (`app/sources/pipelines.py`) every 15 s, idle repos once a minute; the "usually" range and the
  idle bars leave out runs over twice the median (a re-run hours later). Built 2026-10-21 (hub):
  House's answer (`app/desk_pipelines.py`): a `pipeline` screen per running or just-finished run
  (cards by stage and row, edges by index, the panel counting the time on from `since`) and the
  `pipelines` idle card; `rotate` follows the rules above. Built 2026-10-21 (panel):
  `screen_pipeline.c` (cards from the hub's columns and rows, the lines painted into a canvas,
  the time counted on from `since`, two pipelines taking turns) and `screen_pipelines.c`, parsed in
  `desk_pipelines.c`. Checked on a real panel: card names lose a trailing part in brackets
  ("E2E (Playwright · full stack)" is "E2E"), and narrow cards (four stages) put the icon on top
  with two lines of name below.
- Decided 2026-10-21: this idle card replaces the build list on the Code screen (M20), which
  keeps its 16-week commit grid; the hub's Code card and Repos page stay as they are.

**M22. Hub polish** (added 2026-10-23)
- **Home ordering and design.** Home shows its cards in a fixed two-column order. Instead, order
  by what matters now: cards with a problem or something live (alerts, the train, laundry, Now
  Playing) come first, and quiet cards that only say "all good" (Backups, NAS, Services, Outside
  services) fold into a compact strip that opens on a tap. The order also follows the time of day
  (the day and the weather in the morning, the house in the evening). Mockup first
  (`docs/hub-home-mockup.html` has the current Home), then one step per change.
  Decided 2026-10-23 (mockup `docs/hub-home-ordering-mockup.html`): the most important thing
  gets a full-width hero with its own light (a problem, else the train before it leaves, else
  music playing, else an event now); then the other live cards (laundry running or done, an event
  within the hour, an Apple device playing); then the rest in an order per part of the day
  (morning 06 to 10, day, evening 18 to 23, night). NAS, Services, Backups and Outside services
  fold into the status strip as chips with a small meter; a chip opens its card below the strip,
  one at a time, and a card with a problem unfolds on its own. Cards sit in two stacks (wide and
  narrow column) instead of rows; one column on the phone, by rank. The order is made on load and
  again when something starts or stops, sliding into place, never while the pointer is over a
  card or a chip is open. A sky of two soft lights for the part of the day, and a fine grain. No
  clock in the header (as before).
- **Consistency pass.** The pages were built over three weeks from separate mockups. Audit them
  together: spacing, card headers, the loading, empty, error and stale states, number styles and
  units, button and pill styles, and colours outside the tokens in `index.css`. Fix the drift
  into shared components in `components/ui`, one page or pattern per step.
  Audited 2026-10-23: header state pills in different places, three patterns for a page's
  headline numbers, about ten button looks, loading, error and stale texts written per page, 18
  hand-built card surfaces, 30 text sizes, about 150 colour literals (many copies of the tokens),
  and own single-choice switches beside `Segmented`. Decided 2026-10-23: every page with a state
  shows it as a pill on the right of its header (buttons beside it); a page's headline numbers are
  one row of stat tiles; a type scale of about nine sizes, done last. Steps: shared states and
  `Card` in `components/ui`; cards through `Card`; a `Button`; the header pill; stat tiles;
  `Segmented` everywhere; colours to tokens; the type scale.
  **Done 2026-10-24.** In `components/ui`: `Card` and `Surface` (four paddings), `states`
  (`Loading`, `Unavailable`, `PageUnavailable`, `StaleNote`), `Button` and `buttonStyles`,
  `fieldStyles` and `SearchField` (raised, like the buttons), `Segmented` (a radio group),
  `StatTile`, and `PageHeader`'s `status`. The theme has chart colours (`data-*`), the brand
  `violet`, and a type scale of twelve sizes (`text-micro` to `text-giant`); colours outside the
  tokens are data or neutral shading.
- **Motion.** Small and calm, always off with `prefers-reduced-motion`: numbers that move to a new
  value instead of jumping, cards that ease in and out when they appear (train, laundry), a
  press response on the light and music controls, and a soft change between pages. No looping
  ambient animation.
  **Done 2026-10-24.** A press response (`pressable`) on the light and music controls and on every
  `Button`; a soft change between pages through React Router's view transitions (only the content
  panel moves); figures that move to a new value on a refresh (`AnimatedNumber`); on Home, cards
  that arrive rise in, leave by fading out where they were (`CardSlot`), and slide when the order
  changes. None of it on the first load beyond Home's one reveal, and none with reduced motion.
- **Mobile tab bar check.** The bar is Home, News, Portfolio, NAS and More. Check which pages are
  actually used on the phone (Lights and Music may be used more than NAS) and decide the four
  tabs with the owner.
  **Done 2026-10-24:** the owner chose Home, News, Portfolio and Services; NAS moves under More.

**M23. Paperless** (added 2026-10-23)
- Paperless-ngx on the NAS to find important documents back: invoices, monthly statements,
  bills, contracts, policies, payslips and tax letters, mostly mail attachments. Full-text search
  after OCR, correspondents, document types and tags, learned from the owner's corrections. No
  AI on the mail or the documents (decided 2026-10-23; Paperless's own matching is local).
- Stack in nas-docker `paperless/`: the webserver, its own Postgres (`db_paperless`, in
  `host-jobs/dump-databases.sh` and the restore check), Redis, Gotenberg and Tika (mail bodies and
  Office files), and Proton Mail Bridge. LAN and Tailscale only, HTTPS through `tailscale serve`
  like the other services. Originals, the archive copies and the database under
  `/volume1/docker/paperless`, so rclone takes them to Hetzner; a weekly `document_exporter` run
  as a second, readable copy. The Bridge's login volume stays out of the backup (log in again
  after a restore).
- Mail is Proton Mail, which has no IMAP of its own: Proton Mail Bridge runs headless in the
  stack (it needs a paid Proton plan, which the owner has) and Paperless reads it over IMAP. The
  Bridge only listens on localhost, so the image forwards its ports (socat) and the Bridge
  publishes no port: only Paperless, on the stack's own network, can reach it, which keeps the
  plain IMAP inside that network acceptable. Chosen 2026-10-24: `shenxn/protonmail-bridge`
  plus `libfido2`, built on the NAS (`paperless/bridge-image`): its repo follows every Proton
  release but its last published image is Bridge 3.19.0 (April 2025), and the Bridge's own signed
  updates in its volume need that library; the Bridge keeps itself current. Its login in a named Docker
  volume (UGOS folders refuse a root container's folders, and the volume stays out of the backup).
  The Bridge's generated IMAP password sits in `paperless/.env` for the sender scan.
  First login once by hand (`init`, with 2FA); Paperless gets the Bridge's own password, kept in
  Paperless's mail settings, not in the repo.
- Find the senders first (the owner has no complete list, and providers change with each move:
  energy, internet, water, insurance, the landlord or mortgage, the municipality). A one-off
  read-only script over the Bridge's IMAP lists, for every mail with a PDF attachment in all
  folders and years: the sender's domain and address, the number of mails, the first and last
  date and three sample subjects, grouped by domain. It reads headers and the message structure
  only (IMAP `EXAMINE`, `ENVELOPE`, `BODYSTRUCTURE`), never bodies or attachments, and writes a
  CSV on the NAS (never in a repo) for the owner to tick: keep, skip, or "only when the subject
  says invoice". Former providers stay in: their old bills are what is hardest to find. A second
  pass looks for mail without an attachment whose subject reads like a bill (factuur, nota,
  jaaroverzicht, jaaropgave, polis, aanslag, betaalherinnering, invoice, statement), for the
  providers that only send a portal link.
- Keep the list current: the same script, run monthly, reports senders with PDF attachments that
  are not on the list yet (a new provider after a move or a switch), in one Telegram message;
  adding one is a new Proton filter. Rules match on the sender's domain rather than one address
  (providers send from several), and bills sent through a billing platform (a payment or
  e-signature service sending for the provider) get their correspondent from the content, which
  Paperless matches on its own. A tag per home address keeps the documents of a former home
  together; the address itself stays out of the repo.
- Which mail: a Proton label "Paperless", set by one Proton Sieve filter built from the decided
  sender list (2026-10-24): 119 domains kept whole, matched exactly (a parent domain can carry
  both: `service.icscards.nl` keep, `icsmarketing.icscards.nl` skip), nine Apple Hide My Email
  relay addresses one by one, and 24 shops and platforms only when the subject reads like a bill
  or a document. One Paperless mail rule watches `Labels/Paperless`: PDF attachments only, the
  sender as correspondent, then "moves" the mail to the label "Paperless done" (IMAP
  `Labels/Paperless done`): through the Bridge that swaps the two labels and leaves the mail in
  its folder, so the owner's own folder rules are untouched (decided 2026-10-24, instead of a
  folder). The Sieve filter only labels, and sits first in Proton's filter list so no rule's
  `stop` comes before it. Checked 2026-10-24 with Brabant Water: 15 documents filed, each
  mail swapped to "Paperless done" and stayed in its folder. (A correspondent the rule creates
  shows as "Private" until the page is reloaded: Paperless's page caches the list.)
  After the backlog came in (2026-10-24): one correspondent per organisation instead of the
  sender's name (which made "Energyhouse | Info" and "Hans Weekers" two), through one mail rule
  per sender before the general rule (`paperless/mail-rules.py`, from a `from,correspondent`
  list); existing documents merged in place (`paperless/correspondents.py`). Clubs, the
  university, events and LinkedIn moved from keep to subject-only, as their mail brought in
  newsletters, invitations and logos. Documents without a date in their text get the day they
  came in: Paperless reads the date from the document, not from the mail.
  Document types (2026-10-24): Invoice, Statement, Contract, Policy, Payslip, Tax, Warranty,
  Receipt, Order confirmation and Certificate, matched on Dutch and English words in the text
  (`paperless/document-types.py`), existing documents through `document_retagger`; files stored
  as `year/correspondent/title` (`PAPERLESS_FILENAME_FORMAT`). The owner keeps the few
  newsletters that came in; no clean-up.
  A tag per home (2026-10-25): "Home: <name>", matched on the street or postcode in the text
  (`paperless/home-tags.py`, from a NAS-only `data/homes.csv`; the addresses stay out of the
  repos), existing documents through `document_retagger -T`.
  The monthly check for new senders (2026-10-25): `host-jobs/paperless-senders.sh` on the 1st at
  07:00 runs the scan with `--since` and `--known` (the decided lists, plus `skipped.csv` for new
  senders left out) and sends one message in a new hub alert category "Paperless" (routed to the
  NAS chat by default), only when there is something new. Decided 2026-10-24: "mark as read"
  was dropped, as Paperless then only takes unread mail (old bills, and a bill opened within
  its 10 minutes, would be skipped); starring was the other option. Bills that only link to a portal can't be
  fetched; for those the rule can store the mail itself as a PDF.
- Mail already in Proton: per sender, search in Proton's web app and label the results
  "Paperless" in bulk; for the first run the rule's maximum age is set to about ten years, then
  back to 30 days. Paperless remembers which mails it processed, so a mail is never consumed
  twice. Do it a few senders at a time and correct the first documents, so the matching learns
  before the bulk.
- Paper: a consume folder on an SMB share for scans (the iPhone's Files scanner or a scanner),
  and a Paperless app on the iPhone for searching.
- Set up once: document types (Invoice, Statement, Contract, Policy, Payslip, Tax, Warranty),
  custom fields for amount, period and due date, and a storage path by year and correspondent
  (`{created_year}/{correspondent}/{title}`), so the files on disk stay readable without
  Paperless.
- In the hub: Paperless in the service catalog with its health check, the new dump on the
  Backups page, and its documents searchable from the command palette (M25).
  Built 2026-10-25: a `paperless` tile widget (`sources/widgets/documents.py`: documents, the
  inbox when an inbox tag exists, correspondents, from `/api/statistics/` with a read token,
  `PAPERLESS_API_KEY`), its icon from dashboard-icons, and the example catalog entry; the health
  comes from the `paperless` container like every service. The dump shows on the Backups page
  without a change (the hub reads the dump names from the run file).
- Built 2026-10-24 (nas-docker): the stack, its dump and a weekly export (`paperless/`,
  `host-jobs/export-paperless.sh`); the Bridge and the read-only sender scan
  (`paperless/sender-scan.py`, a CSV per domain with a `decision` column).
- Steps: the nas-docker stack and backup first; then the Bridge and the sender inventory; then
  one mail rule for one sender; then the other senders and the old mail; then the monthly
  new-sender check and the hub's parts.

**M24. AdGuard Home** (added 2026-10-23; research under Open items, "Ad and tracker blocking")
- AdGuard Home on the NAS blocks ads and trackers for every device in the house, apps and TVs
  included, as the DNS server the router hands out. A stack in nas-docker `adguard/`; first check
  that nothing on the NAS listens on port 53 (UGOS, Docker's own resolver). Upstream Quad9 over
  DNS-over-HTTPS; standard block lists to start, the owner's own allow list for anything that
  breaks.
- The internet keeps working without the NAS: the router hands out the NAS as DNS server 1 and
  Quad9 (`9.9.9.9`) as server 2 (router, LAN settings, DNS values: "Statisch"); some devices ask
  server 2 now and then, so a little gets through, accepted. The NAS itself uses Quad9 directly.
  Only switch the router once AdGuard answers; "DNS-proxy" undoes it. A used thin client can
  later replace server 2 (kept equal with AdGuard Home Sync) if the leaks bother.
- Devices away from home: optionally AdGuard's Tailscale address as the tailnet's DNS server, so
  phones and laptops are filtered anywhere; decided when building, as a NAS outage would then
  also take DNS away from those devices.
- In the hub: AdGuard in the service catalog with its health check, and a "Blocked today" tile:
  the day's queries and the share blocked (`/control/stats`, read-only, credentials in `.env`),
  an hourly sparkline and the most-blocked domain. Which device asks for what is browsing
  history: counts only, never per-device lists, on Home and on the panels. An alert when AdGuard
  stops answering (every device then falls back to Quad9 unfiltered).
- Steps: the nas-docker stack, tested from one device with its DNS set by hand; then the router
  switch; then the hub's tile and health check.
- Built 2026-10-25 (nas-docker `adguard/`): `adguard/adguardhome:latest` as user 1000 (UGOS
  folders refuse a root container; Docker lets the container's user listen on 53), DNS on the
  LAN address only (`192.168.1.242:53`: UGOS's own dnsmasq holds 53 on loopback, so `0.0.0.0:53`
  is refused, and the Tailscale address appears too late after a reboot),
  the admin page on 8053 (18053 over Tailscale HTTPS); no setup wizard, as its first-launch
  check demands root: it starts from a ready `AdGuardHome.yaml` (nas-docker
  `adguard/AdGuardHome.yaml.example`, the password hash filled in on the NAS); upstream Quad9
  over DoH. Tested on the NAS with `nslookup`; the router switched the same day.
- Hub, step 1 (2026-10-25): AdGuard in the catalog (Monitoring) with a tile widget, the last 24
  hours' queries, blocked and share blocked from `/control/stats`, as AdGuard's own "hub" user
  (AdGuard has no read-only users; its password is `ADGUARD_API_KEY`). The container check
  already alerts when it is down.
- Hub, step 2 (2026-10-25): `/api/dns` (collector `sources/adguard.py`, every minute): the last 24
  hours' totals, the hourly buckets, the most-blocked domain and whether blocking is on; never
  `top_clients`. On Home an "Ads blocked" chip in the status strip (the share, and a meter of the
  24 hours where an hour without a lookup is a gap) that folds its card: the blocked count, a
  ring for the share, the hourly blocks and the most-blocked domain. A warning (the card unfolds
  and can be the hero) when AdGuard has not answered for 3 minutes, or blocking is paused. The
  strip now holds six tiles: three a row from tablet width, all in one row from 2xl, two a row
  on the phone.
- Hub, step 3 (2026-10-25): the "AdGuard Home" alert rule (Alerts, Rules; on, 5 minutes): a
  warning to Telegram when AdGuard has failed that long, and "resolved" when it answers again.
  Each minute the collector also sends one real lookup to AdGuard's DNS (`adguard.dns`, the
  NAS's LAN address, in the local config only; a plain UDP query, no new dependency); any
  answer counts, a SERVFAIL too. With that check DNS decides, and an admin page that is down
  only leaves old counts; without it the admin page decides. M24 is complete apart from the
  optional tailnet DNS for devices away from home.

**M25. Command palette** (added 2026-10-23)
- ⌘K (Ctrl-K) opens a search box over any page; on the phone a search button in the page header.
  Type a few letters, arrows to choose, Enter to go. Fuzzy matching, recent choices first.
- Finds: the pages and the Settings sections, the services (opened on the LAN or Tailscale
  address as the tiles do), the repos, the containers (their logs in Dozzle), and Paperless
  documents by title and content (through the hub, which keeps the Paperless token).
- A few actions through the hub's existing endpoints: lights on and off, music play, pause and
  next. Nothing that deletes or imports.
- Built in the hub without a new dependency unless the owner chooses one (cmdk was the obvious
  candidate). Keyboard and screen reader friendly; the hub's style.
- Decided 2026-10-25: built in the hub, no cmdk; four steps: the palette with pages and Settings
  sections, then services, repos and containers, then the actions, then Paperless documents.
- Step 1 (2026-10-25): `CommandPalette`, a native modal `<dialog>` with an ARIA combobox over a
  listbox; ⌘K or Ctrl-K anywhere, a Search button in the sidebar and a search button in the
  phone's top bar. `lib/fuzzy.ts` matches a label's letters in order (word starts and runs
  first); descriptions and keywords need each word as typed. The last five choices are kept in
  `localStorage` and come first. Settings sections moved to `lib/settingsSections.ts`.
- Step 2 (2026-10-25): services (their tile's link, in a new tab), repos (on GitHub) and
  containers (their logs in Dozzle through its `/show?name=` page, with the stack beside them;
  only while Dozzle is in the catalog). The palette asks `/api/services`, `/api/repos`,
  `/api/docker` and `/api/hosts` each time it opens, not on every page load; these rows show
  once something is typed, or as recent choices.
- Step 3 (2026-10-25): five actions, first in the empty list after recent choices: lights on and
  off (the living room, `POST /api/lights/room`), play, pause and next track (`POST
  /api/music/control/…`); the same writes as the Lights and Music pages, no new ones. The
  palette says how it went: "done" for a moment and then it closes, or the hub's reason and it
  stays open. Lights on and off left with the Lights page on 2026-12-14.
- Step 4 (2026-10-25): Paperless documents by title and content. `GET /api/documents/search?q=`
  (collector `documents_api.py`, read-only) asks Paperless's full-text search with the
  widget's address and token, so the token stays on the NAS, and answers with titles,
  correspondents and dates only; the query is never logged. Paperless not answering is an
  answer too (`available: false` and the reason, shown under the results). The palette asks
  from three letters, once typing pauses for 250 ms; the matches come after the hub's own
  rows, in Paperless's order, and open on the document's page in Paperless. M25 is complete.

**M26. AI** (added 2026-10-23; mockup `docs/hub-ai-mockup.html`)
- The owner's Anthropic API key (NAS-only `.env`) for a few written extras. Every result is made
  on a schedule and cached by a hash of its input; a page or panel never waits on the API, and
  without it (down, or the cap reached) the hub shows what it had, or nothing extra.
- Features, each with its own switch in Settings:
  1. **Update notes** (first): for each image Watchtower updated, what changed and whether
     anything needs doing, from the release notes (public data); for the pinned Immich, a
     warning when a new release has breaking changes. Added to the Telegram update report.
  2. **Morning digest**: weekdays at 06:30, one short paragraph in Telegram (backup, updates,
     disks, alerts, weather, the train, the first event) and a Briefing screen on the Now panel
     until 09:00.
  3. **Headlines, one story per event**: hourly from 06:00 to 23:00, headlines from several
     feeds about the same event grouped into one story with a one-sentence summary and every
     source linked; on the News page and the Headlines panel screen.
  4. **Alert explainer**: for ERROR alerts, a likely cause and what to try first, from the last
     log lines (emails, IP addresses and tokens removed in the collector before sending), added
     to the alert a minute later. It suggests; it never acts.
- Models: Haiku for the scheduled features, Sonnet for the alert explainer. Estimated well under
  EUR 1 a month for all four.
- Cap (decided 2026-10-23): EUR 5 a month. The hub adds up each answer's token usage in SQLite,
  sends a Telegram note at 80% and stops calling at 100% until the 1st. A spend limit on the
  key's workspace in the Anthropic Console, a little above it, as a backstop.
- Not for the mail or Paperless (decided 2026-10-23), and no `/ask` in Telegram.
- Data sent: public text and the hub's own house state (redacted logs); no calendar titles beyond
  the first event's time and name, no portfolio amounts.
- Decided 2026-10-25: the official `anthropic` Python SDK (2.3.0, with its own `httpx2`); the
  Watchtower report waits for the update notes and goes out once, with a note under each
  image (as it was when Claude does not answer); five steps: the foundation, update notes,
  morning digest, grouped headlines, alert explainer. Models `claude-haiku-5-5` ($0.10 / $0.50
  per million tokens) and `claude-sonnet-5-5` ($2 / $10).
- Step 1 (2026-10-25): the foundation, no feature yet. `collector/app/ai.py`: one `ask()` for
  every feature, which answers from `ai_answer` for an input it has seen (sha256 of feature,
  model, system and prompt), refuses when the feature is off, the key is missing or the cap is
  reached, records each call's tokens and price in `ai_usage`, and sends one Telegram note a
  month (category "AI") past 80%. The cap is counted in dollars, so it stops a little before
  EUR 5. Refusals, cut answers and API errors are no answer. Settings, AI (`/api/ai`): the
  month's spend against the cap and, as features arrive, a switch for each (off until switched
  on). `ANTHROPIC_API_KEY` in the NAS's `.env`.
- Step 2 (2026-10-25): update notes (`collector/app/update_notes.py`, switch "Update notes").
  The hub keeps each image's OCI `version` and `source` labels by image ID (Docker copies them
  onto the container; kept because Watchtower removes the old image). When Watchtower's report
  comes in with updates, `/api/notify` answers at once and sends the report from the
  background: per updated container the from and to versions, and from its GitHub repo the
  releases after the old version up to the new one (no drafts or prereleases, at most 5, 3000
  characters each), which Haiku turns into at most two sentences ("Nothing to do." when so).
  The report waits for its notes 180 s at most and goes out once; the Watchtower line template
  gained `{versions}` and `{note}`, and a line left with only empty tags (`<i></i>`) is left
  out like an empty one. Without the switch, or an image without labels, the report is as
  before.
- Step 2b (2026-10-25, decided the same day: every exact pin, a message only when breaking):
  `collector/app/pinned.py`, daily at 09:00, part of the "Update notes" switch. Every running
  container whose tag is a full version (`v3.3.1`, `2.2.1`, `3.3.1.0`; not `18-alpine` or `8`)
  and whose image names its GitHub repo, one per repo (the newest pin; Immich's server, not its
  machine learning); the releases since (no betas, at most 8). When the newest is one not yet
  judged, Haiku answers BREAKING or NONE; BREAKING sends one warning (template "Pinned image:
  breaking changes", category updates) with what to do and the release's page; NONE is
  silent. Each newest release is judged once (`pinned_judged`). Today: Immich and Uptime Kuma.
- Step 3a (2026-10-25): the morning digest in the hub (`collector/app/briefing.py`, switch
  "Morning digest"). Weekdays at 06:30 the hub turns its cache into short facts (the backup,
  storage and pools over 90%, disks, updates since about 16:30, open alerts, pinned images
  behind, the weather now and today, the morning train, the first event's time and title
  only; no portfolio) and asks Haiku once, with structured output, for three forms: a
  paragraph, one line and four facts (cut to 70 and 30 characters). The paragraph goes to
  Telegram (category "Morning digest", template "Morning digest", sent through quiet hours);
  the rest is `/api/briefing`, shown until 09:00. On Home a Briefing card, live while shown,
  so it leads the morning right after the train (never the hero). Settings, AI: "Write one
  now" (`POST /api/ai/briefing/now`), which also sends it. `ai.ask` takes a JSON schema.
  Step 3b (2026-10-25): the Briefing screen on the Now panel, right after the clock, until
  09:00 on the digest's day (hub `desk_briefing.py`, text in Latin-1 for the fonts; firmware
  `screen_briefing.c` and `desk_briefing.c`): the line in large type (three lines at most,
  cut with "..."), the four facts as rows with a violet dot, and "written by Claude at
  06:30". Built 2026-10-25; to be flashed onto the Now panel.
- Step 4 (2026-10-25, decided the same day: replace the headlines on News and the panel; most
  covered first): `collector/app/news/stories.py`, switch "Grouped headlines". Hourly at a few
  past from 06:00 to 23:00, Haiku gets the last 12 hours of articles from every feed (at most
  80, numbered, source, title and the feed's first line) and returns, with structured output,
  which report the same event, and one sentence for each story more than one feed carries
  (only from those lines, in the language of most of its sources). The headlines job builds
  up to 6 top stories from it: most feeds first, then the newest; each led by its newest
  article with a lead picture under that article's own title, the others as its sources.
  Without a grouping younger than 8 hours (AI off, the cap) the headlines are the newest per
  group, as before. News: "Top stories · grouped by Claude", the sentence on the lead, "Also
  in" with a link to each other feed's article, "+N" on each badge. The panel's badge shows
  "+N" too (hub only, no new firmware).
- Step 5 (2026-10-25, decided the same day: container alerts only, a reply in Telegram):
  `collector/app/explainer.py`, switch "Alert explainer". When a "container down" (ERROR) or
  "restarting" (warning) alert went out, a minute later the hub reads the container's state
  (exit code, OOM kill, restarts, last health check) and last 200 log lines over the Docker
  socket (read-only), adds the NAS's storage and memory, redacts emails, IPv4 and IPv6
  addresses and MACs, passwords in URLs, bearer tokens and JWTs, `key=value` secrets and long
  tokens, and asks Sonnet (`claude-sonnet-5-5`, effort medium, structured output) with its
  server-side fallback (`fallbacks: "default"`, beta `server-side-fallback-2026-07-01`; a
  fallback answer is counted at the price of the model that gave it). The likely cause and up
  to three things to try go out as a reply to the alert's own message (template "Alert
  explainer"; the hub now keeps each sent message's Telegram id) and in the message log. Held
  or failed alerts are not explained. It suggests; it never acts. M26 is complete.

**M27. Panels made to look at** (added 2026-10-25; mockup `docs/design-review-2026-10-mockup.html`)
- From the design review of 2026-10-25: new screens made for the desk, and every existing screen
  lifted beyond its information. Replaces "no ambient mode" (2026-10-10) as far as screens go: a
  screen may be mainly beautiful, as long as it turns in the rotation like the others: every
  turn, no quiet-hours-only showpieces.
- How: the hub paints a screen's rich layer (light, glow, grain, art) as a 720 x 720 JPEG with
  Pillow, as it does for headline pictures; the panel shows it through the hardware decoder and
  adds what is live (the time, words, one or two moving shapes) in LVGL. A picture changes only
  when its data does.
- Chosen new screens (letters as in the mockup):
  - A Living sky (Now): a slowly flowing gradient in the colours of the sky now (golden hour,
    noon, dusk, night, greyed by rain), the time in it, what the light does next.
  - B Night sky (Now, after dark on a clear night): the moon in its phase where it stands, the
    stars, a constellation that is up, the town's glow, now and then a shooting star.
  - C Orbit clock: hour, minute and second as bodies orbiting a warm sun, the second trailing.
  - E Photo of the day (Home): Immich's "on this day", drifting, on a frosted label.
    Picked locally, no AI call: Immich's own face recognition marks which named people are in a
    picture, so a picture with people you named comes first, then the others (landscapes and
    the like are fine); Immich's smart search (local CLIP)
    leaves out text-like pictures (receipts, screenshots, documents, whiteboards). Nothing goes
    to Anthropic. Needs an Immich key that may read memories, photos and people.
  - F Art of the day: a generative piece painted by the hub each morning from the date
    (a flow field in a palette of the season), numbered.
  - H The year: 365 days as a dial of week-spokes, the days gone in violet, today glowing.
  - I Rain radar (Now, in the rotation only while rain is expected within two hours): Buienradar's radar loop
    around home, the next two hours as bars.
  - J Your week (Now): seven days as columns from low to high with the line of the highs, the
    sky, the rain and event dots. Needs the forecast for 7 days instead of 2.
  - K Countdown (Now): the days to a trip or birthday from a calendar event marked as a
    countdown, a dot per day left.
- Chosen improvements: L the train's route as a line with the train moving along it; M Music as
  a wall of eight covers over the colour of what plays; N arrival motion on every screen (the
  ring sweeps, the number counts up, the small charts draw in, once per turn).
- Not chosen: D daylight ring, G word clock.
- Chosen: every existing screen lifted (all 21, mockup section 03). What you read stays where it
  is; each screen gets one signature visual:
  - Now. Clock: the sky with cloud layers and a low sun, rain falling over it when it rains.
    Your day: the temperature line glowing from blue to amber, stars in the night hours, a
    pulsing dot for now. Calendar: the event that is on lit in its calendar's colour, a ring
    for the minutes left, a bright point moving along the day. Headlines: the lead picture full
    bleed, its title on frosted glass. Error takeover: a slow red pulse with rings going out.
  - Home. Now Playing: the cover's colours wash the screen, the cover lifts off it, a record
    turns behind it. Lights: each group glows like the lamp, by its brightness. Air: motes
    drifting behind the numbers, the CO2 ring and the 8-hour line glowing. Laundry: the one
    machine that runs gets the screen (usually only one does): a large porthole with a chrome
    rim, rolling water and bubbles, a ring for the time left; the other machine is one line
    below; side by side only when both run; done is a green tick. Apple devices: the rooms as
    glass tiles, devices as glowing orbs, pulses along the mesh.
  - House. NAS: a glowing gauge, the disks as platters. My sites: a heartbeat line per site.
    Services: light travelling in from each service to a centre check. Tailnet: traffic as
    particles along each link. Code: sixteen weeks as a small isometric city. Portfolio: a
    glowing line with soft light under it. Top movers: tiles lit from within by the move.
    Media: the poster's colours behind the page. Backups: a seal with a turning ring, data
    travelling from the NAS to Hetzner. Alerts: each lit in its severity, the worst largest.
    Pipelines: light flowing along the job graph, the running job shimmering.
  - The moving part stays one or two LVGL objects per screen (a pulse, particles on a line, a
    ring); the rest is in the hub's picture, so the panels' task queue is not loaded (Gotchas,
    LVGL).
- Chosen for the hub: O Lights as a floor plan (the living room from above, each light a pool
  of its warmth and brightness; the lights placed once in Settings by dragging); P a useful empty
  reading pane on News and Saved ("Read next": the top story, the saved article you are halfway
  through, a group with unread news); Q a Weather page (now, today's curve with the night shaded
  and the rain below, the week as ranges, the radar from I); R motion on load (lines draw in,
  gauges sweep, bars grow, once per page load, never with reduced motion).
- Fixed first, before the rest of M27: S, Music goes blank while Spotify pauses the hub. Keep
  the last answer and say until when Spotify paused it; the controls wait until then. Done
  2026-10-25: the pause and the last answer are kept in the database (a restart neither asks
  Spotify inside the window nor goes blank); with no last answer the page still shows the
  favourites; `/api/music` carries `paused_until`.
- W: a running pipeline keeps taking House over (M21), but a finished run leaves sooner: a
  green run after 1 minute, a red one after 5 (today both 5). A run waiting at a gate stays 5.
- Steps (2026-10-25): 1 the foundation (the hub paints a background per screen kind, the panel
  draws it under the live text), proven on the Clock; 2 N arrival motion on every screen; 3 the
  lifted screens, Now, then Home, then House; 4 the new screens A, B, C, F, H, I, J, K, then E;
  5 L and M; 6 the hub pages O to R. The screens that are mainly beautiful (A, B, C, F, H) are
  panel only; I, J, K and E also get a view in the hub (2026-10-13). Panel steps are checked on
  a board on the cable (update.py, shot.py).
- Step 1 done 2026-10-25: `app/desk_backgrounds.py` gives a screen with a painter a
  `background` path keyed by what it shows, painted with Pillow on the panel's first request
  (`app/paint.py`, `app/paint_clock.py`) and kept, the newest six per kind; the Clock copies it
  into its canvas (its own plainer sky without one) and lets 16 streaks fall while it rains,
  at a full 30 steps a second. Clouds are crisp layered shapes, not soft noise (the owner's
  wish, the same day): banks on an overcast sky, a few apart under the words otherwise.
- Step 2 done 2026-10-25: `panels/firmware/main/arrive.c`. A screen registers its parts once;
  screens.c starts them as it loads a screen, while the light is down. Rings and bars sweep
  (Calendar, Train, Laundry, Media), numbers count up with their ring (Air's temperature, CO2
  with its ring; Money's gain), charts draw in left to right through a widening clip box
  (Day, Air, Money, Code, Sites, Backups, the NAS sparklines), 700 ms, ease-out, the charts
  90 ms apart. NAS keeps its number still: its gauge is drawn once into a canvas and would not
  follow. A part the screen itself changes while it moves stops where the screen put it.
- Step 3, the Now panel, done 2026-10-25. `panels/firmware/main/backdrops.c`: every screen
  but the Clock keeps its background as the JPEG and decodes it only as it turns in, into one
  of two shared 720 x 720 buffers (a decoded picture per screen would not fit on House). The
  hub paints the light and texture; the panel keeps drawing the data on top, in see-through
  canvases, so the arrival motion still works. Day: night hours as dusk fields with stars,
  a smooth glow under the line, a breathing dot at now. Calendar: a wash in the colour of the
  event on now (the next one faintly), the now marker as a comet. Headlines: the lead picture
  edge to edge with its title on frosted glass (painted from the hub's own copy). Takeover:
  rings going out from behind the words. Measured on a board: a transformed object (scaled)
  is drawn into a layer every frame, and what a moving object uncovers is redrawn, so the
  rings grow by their real size and only to 450: 30 frames a second (6 before). A painter
  change bumps `desk_backgrounds.VERSION`, or the stored pictures stay.
- Step 3, the Home panel, done 2026-10-25. Now Playing: the cover's own colours, blurred and
  saturated, wash the screen (from the hub's stored cover); the panel's own light steps
  aside, the progress glows. Lights: drawn on the panel, not by the hub, so a tap changes the
  light at once: each lit group throws a pool of its white behind its tile, larger the
  brighter, and the tiles are glass. Air: a glow round the ring in the colour of the air;
  motes drift while it shows. Laundry: the one machine that is on alone and large, its words
  beside it, the other as one glass line (both side by side only when both are on); a chrome
  rim from the hub, a highlight on the glass, bubbles rising while it runs (12.5 a second
  through the door's clip). Apple devices: the rooms that play lit from within, the others
  glass.
- Step 3, the House panel, done 2026-10-25. One painter for all twelve House screens
  (`app/paint_house.py`): a light where the screen's main thing sits, coloured by how things
  stand (violet the hub's own, green all well, amber to look at, red wrong; Money stays violet,
  as its chart's colour follows the period chosen on the panel); the screen's own violet light
  steps aside and its tiles turn to glass (`backdrops_aside`, `backdrops_glass`). The running
  pipeline has light flowing along the lines into the jobs still to finish. W done too: a run
  that passed leaves House after a minute, one that failed after 5.
- The House redesigns, done 2026-10-26 (the owner's choice, before the rest of step 4): Code as
  a small isometric city painted by the hub (`app/paint_code.py`), the grid and bars stepping
  aside and today's block breathing; Sites with a heartbeat line per tile and a pulse along it
  (flat and red when down), the 30-day strips kept; Services as a constellation, a line from
  each service to the check and light running inward (the incident card unchanged); Tailnet
  with three particles flowing along each live link; Backups' ring of dots turning round the
  seal (12 dots: a frame stays under LVGL's 32 changed areas); Media in its first download's
  poster colours, once the hub has that poster. Dropped: the turning record on Now Playing
  (a rotated picture every frame).
- Step 4 placements (2026-10-25): C Orbit clock on House (it has no clock), F Art on Home,
  H The year on Now. A and the Clock: the Clock stays; the living sky shows by day and the
  night sky takes its place after dark on a clear night.
- Step 4, first part, done 2026-10-25: the pieces. A piece is a painted picture with words the
  hub places (`app/desk_pieces.py`); one firmware screen shows any of them
  (`screen_piece.c`, `desk_piece.c`), with the panel's own time where a piece asks for it.
  Done: A the living sky (layered waves of light in the sky's colours, the sun low over them,
  what the light does next), B the night sky (stars, the Milky Way, the constellation that is
  up, the moon in its phase, the town's glow; only on a clear or partly clear night), H the
  year (a dial of week-spokes, the days gone violet, today glowing), F the art of the day (a
  flow field in the season's palette), C the orbit clock (the panel moves the hour, minute and
  second round the painted sun, the second with a tail). The pieces drop first from an answer
  too big for an old board. A painting over 150 kB is made again at a lower quality (the art
  came out at 197 kB, over the panel's 160 kB). Still to come: K, J, I, then E.
- Step 4, second part, done 2026-10-26. K the countdown: `app/sources/countdown.py` reads the
  shown calendars a year ahead hourly for "⏳" or "#countdown" in a title (and counts each of the
  next seven days' events for J); the days left large in a ring of dots in the calendar's
  colour, the next countdown below. J your week: the forecast now asks Open-Meteo for 7 days
  with each day's sky and highest chance of rain (days 1 and 2 as before); seven columns from
  low to high, a line through the highs, the sky as an icon, event dots, today on glass (pieces
  take 32 labels since). I the rain radar: `app/sources/radar.py` fetches Buienradar's frame
  every 5 minutes only while rain is coming, the map once a day; Buienradar's map restyled in
  the panels' colours (its own bright green and navy did not fit), home placed by a fit on Den
  Helder, Vlissingen and Groningen, the next two hours as bars. E the photo of the day:
  `app/sources/photo.py` reads Immich's memories each morning, named people first, text-like
  pictures left out (smart search ranks the day's pictures against "a screenshot, a receipt, a
  document ..."; the most text-like third goes, and any picture without a camera); the picture
  edge to edge with how long ago and who on frosted glass. Checked on a board with the real
  week and radar; the countdown and the photo with made-up data (the Immich key is NAS-only).
  Not done yet: the hub views of I, J, K and E (2026-10-13). Decided the same day: the week (J)
  and the radar (I) become part of Q, the Weather page (step 6); the countdown (K) and the
  photo (E) are Home cards, next.
- K and J made more striking (2026-10-26, asked for before the hub views): K is a tunnel of
  light, one glowing ring per day left (at most 60) in the calendar's colour, closing in on a
  white-hot core, the day, with sparks streaming out of it on the panel; the number and the
  words below. J is a landscape: each day its own sky (sun, clouds, slanting rain as likely
  as forecast, snow, a bolt, banks of mist), blended into the next; the highs a ridge, warm or
  cool by the day, with snow on the peaks of days at 3° or less; a misty range and the lows in
  front, haze between them; today in a beam of light; the events as lanterns at the foot.
- Home cards for K and E (2026-10-26): `/api/countdown` and `/api/photo` (with
  `/api/photo/picture`, the preview the hub keeps in memory) serve what the panels show. The
  photo of the day is a wide card, high in the calm order (after the briefing in the morning),
  only on its own day; the countdown a calm narrow card at every part of the day while one is
  ahead, a tunnel of rings with sparks as on the Now panel. The week and the radar wait for Q.
- Step 5 done 2026-10-26. L: the train's route is a line across the foot of the Now panel's
  train screen, a dot per stop with its time above and its name below, where you board lit;
  no moving train (it still leaves the panel when it departs, the owner's choice). The names
  are measured: the ends keep their full name, the stops between take what is left; with more
  than four stops the names take turns in two rows and "Centraal" is written "C.". The route
  now fits beside a disruption notice too. M: Music is a wall of eight covers over a wash in the
  colour of what plays (`app/paint_music.py`): the favourites, then the last four different
  playlists or albums played (from one recently-played call; a playlist's name is looked up
  once, and one Spotify does not show this app, or a track from liked songs or an artist,
  counts as its album), each a tap to play from the start (`/api/desk/music/recent/{i}`); the
  tile that plays has a light rim and an equaliser. The hub's Music page mirrors it: "Played
  lately" under the player on a wide screen (after the favourites on the phone), a tap plays
  one (`/api/music/recent/{i}/play`).
- Step 6, O done 2026-10-26: the Lights page shows the living room from above beside the group
  cards (above them on the phone): each light a pool in its own white and brightness, breathing
  softly (still when reduced motion is asked for), only while it is on; off lights as dim dots.
  A tap on a light selects its group: its lights ringed, its card outlined (the owner's choice:
  nothing switches from the plan). Settings, Lights places it once: the room's width over its
  depth, each light dragged where it hangs (or moved with the arrow keys), and kitchen, table,
  sofa and TV outlines to show, drag and turn; kept as one setting (`/api/lights/plan`).
  Unplaced lights wait in a row along the top wall.
  Removed 2026-11-16 (not used): the Lights page shows the group tiles only, and Settings has
  no Lights section; `/api/lights/plan` is gone (the stored `lights_plan` setting is left unused).
- Step 6, P done 2026-10-26: before an article is picked, the reading pane on News and Saved
  (wide screens) says what to read next: the top story (on News the first top story not read
  yet), the newest saved article halfway through (90% read counts as done; else the newest not
  started) with how many minutes are left, and the group with the most unread news (on News it
  filters the list to that group's unread; on Saved it opens News there, `/news?group=<id>`).
- Step 6, Q done 2026-10-26: a Weather page (`/weather`, in the navigation; the Home card links
  to it): now (the Home card's ring and sun), today by the hour from Open-Meteo (the temperature
  as a warm line, the night shaded from sunrise and sunset, the chance of rain as bars, a line
  for now), the week as ranges on one scale with each day's sky and chance of rain (J in the
  hub), and the rain radar while rain is coming (I in the hub: the panels' restyled map, wider,
  `/api/radar/map`; words while dry or before the first frame). The weather routes moved to
  `app/weather_api.py` (main.py had reached 500 lines).
- Step 6, R done 2026-10-26: motion on load in the hub, once when a chart first shows (a refresh
  keeps it as it is) and never with reduced motion: lines are revealed left to right and their
  fill follows (Portfolio, the NAS and Docker sparklines, Air, today's weather; a widening clip
  on the <svg>, as the lines keep a non-scaling stroke that dashes do not follow), rings and
  gauges sweep to their value (storage, CO2, Today, the train, laundry, alerts, allocation,
  reading progress), bars grow from their base (bar strips, meters, the week's ranges, the
  chance of rain). Shared keyframes in `web/src/index.css` (reveal, fill-in, sweep, grow,
  grow-x). The site rings' mosaic stays still. That completes M27's hub pages, O to R.
- Panel review, 2026-10-26 (the owner: the orbit clock lags, the radar is a bit ugly, the year
  dial and the art of the day need a stunning overhaul). Orbit clock: 25 steps a second, and the
  panels no longer redraw every screen on every answer (only changed data gets a new version;
  the NAS gauge, 0.7 s to draw, stalled the panel every minute). Radar, chosen from three
  mockups (contour, glow, dot grid): contour. The land is the hub's own outline (Natural
  Earth's 1:10m land and lakes, public domain, clipped to Buienradar's picture and simplified to
  about 100 m, `collector/app/radar_coast.json`), as Buienradar's map has the rain drawn in and
  showed its pixels blown up; Buienradar's map is no longer fetched. The rain in four smooth
  bands by its strength, each with a fine edge line, dashed rings at 10, 25 and 50 km; the same
  on the Weather page. Year (H), chosen from three mockups (orbit, daylight flower, the sun's
  path): the orbit. Earth's path round a warm sun at a slant, a tick where each month starts,
  the days gone as a glowing trail in the seasons' colours, Earth at today lit on its sun side;
  the day's number large at the foot, the days left beside it; the panel breathes a halo round
  Earth (four seconds, from the screen's one-point `path`). Art of the day (F), chosen from three
  mockups (landscape, harmonograph, Bauhaus; one style, not turns): a landscape. Six ridges
  fading into mist under a sky in the season's palette, at dawn, dusk or night (with stars),
  the sun or the moon low above the skyline; all of it seeded by the date, and the words name
  it ("Ridges at dusk, autumn"). That completes the panel review.
- Step 4 decisions (2026-10-26): K counts down to an event with a marker in its title ("⏳" or
  "#countdown", left out on the panel); I paints from Buienradar's own radar picture with its
  map, cropped round home (read-only, as the weather already is); E reads the Immich on the NAS
  with an `IMMICH_API_KEY` in its `.env` (the owner makes the key: memories, photos, people).
- Not chosen: T a calendar week, U Paperless's new documents on Home or in the digest, V a live
  preview per panel in Settings, X picking each panel's screens in Settings.

**M28. Running** (added 2026-10-25, to look into; mockup `docs/hub-running-mockup.html`)
- The owner runs with Runna (subscribed) and Strava (free). Goal: the runs as a beautiful screen
  on a desk panel and a Running page in the hub: the route, pace, distance, the week's distance
  against the plan, the last run and the next session. Insights into the running itself may live
  outside the hub.
- Sources, as found on 2026-10-25:
  - Strava API: since 2026-06-01 creating an API app needs a paid Strava subscription
    (Standard tier; the free account is not enough). A personal app stays in "single player"
    mode (only the owner's account; reads 100 per 15 minutes, 1,000 a day). The API agreement of
    2026-06-01 forbids using API data in any AI application (also in a prompt; Strava's own MCP
    connector is the only exception), caps how long its data may be cached at 7 days, deletes
    within 48 hours, and lets a user's data be shown only to that user. The 7-day cap rules out a
    year of history kept from the API; webhooks are expected for new activities and deauthorising.
  - Runna: no public API. Its runs reach Strava (and Apple Health through the Runna or Apple
    Watch app). Runna's Calendar Sync gives an iCalendar (ICS) feed with the upcoming plan
    workouts and, as chosen in the app, the completed ones: enough for the next session, the
    planned week and the race date. The hub already reads CalDAV; an ICS URL is one more source
    (the URL is a secret: NAS-only `.env`).
  - Apple Health: the owner's own data, no Strava terms. Health Auto Export (iOS, Premium for its
    REST automation) posts workouts as JSON, with the route points and heart rate, to a URL;
    the phone could post to the hub over Tailscale (a new write endpoint, with a key, as the
    phone is not same-origin). Needs: the runs recorded on an iPhone or Apple Watch, and a
    paid app (a new dependency: ask first).
  - Strava's bulk export (Settings, My account): every activity as GPX or FIT in a zip, by hand.
    Good for filling the history once (the year of routes), not for the last run.
- Candidate screens (letters as in the mockup): A Last run, the route as a glowing line coloured
  by pace with a light running along it, distance, pace and time; B The week, seven columns of
  done against Runna's planned distance and a ring for the week; C Next session, Runna's workout
  as blocks by effort ("Tomorrow, 6 x 800 m"); D Your streets, every route of the year layered,
  brighter where run more; E Splits, a bar per kilometre over the elevation; F Race countdown,
  the days to the race and the plan's weeks as a ring; G The year, kilometres per month as a
  dial; H Every day of the year as a grid lit by distance.
- The panel way (M27): the hub paints the route, the streets and the glow as the 720 x 720
  picture; the panel adds the numbers and one moving object (the light along the route). The
  payload stays small: no route points on the panel.
- Hub: a Running page (last run large, the week against the plan, next session, the year's
  streets, monthly distance, personal bests) and a Home card on a day with a run or a session.
- No map tiles from outside (no third-party requests): the route is drawn on its own, or over
  streets the hub draws once from an OpenStreetMap extract of the town kept on the NAS.
- Privacy: routes start at home. Never in the public repo: fixtures and PR screenshots use made-
  up routes. No route or heart rate goes to Anthropic.
- Insights, outside the hub if need be: with a Strava subscription, Strava's official MCP
  connector in Claude (read-only, the only allowed AI use of Strava data); otherwise Claude Code
  on the owner's own Apple Health or bulk export, by hand. In the hub only figures it computes
  itself (weekly load against the four weeks before, the long run's share, easy pace at the same
  heart rate over time, consistency), no AI on Strava data.
- Answers (2026-10-25): the runs are recorded on an Apple Watch, so Apple Health is the main
  source and Runna's feed adds the plan. Strava's API is not used for now (maybe later, with the
  Runna and Strava bundle, while Runna runs on). Screens: A (loved), B, C and D chosen, H only if
  more stunning (two new versions in the mockup), not E, F, G. Chosen for A: A2, the route
  over the town's streets (not A1 neon, not A3 heart-rate wall).
- Health Auto Export, checked 2026-10-25: the REST automation needs Premium ($0.99 a month, $5.99
  a year or $24.99 once; Basic, $2.99, has no automations). A workout carries the route points
  (latitude, longitude, altitude, time, speed), heart rate over time, distance, elevation up and
  down, cadence, energy, temperature and humidity. Not in it: splits (the hub works them out from
  the route), running power and form, and Runna's session name (that comes from Runna's feed).
  iOS decides when an automation runs and Health cannot be read while the phone is locked, so a
  run arrives some minutes to hours after it ends (opening the app sends it at once). Runna's
  watch app writes workouts and routes to Health once allowed in Health's settings.
- D draws only the streets actually run, so it shows the real town (the parts run often
  brightest); over the town's own streets from OpenStreetMap it reads as its map. The town is
  never named in the repo; the mockup uses a made-up one.
- A's moving light needs the route on the panel: about 64 simplified points (under 1 kB).
- Decided 2026-10-26: Health Auto Export Premium is the runs source (the owner buys it), and the
  runs show on the Now panel.
- Steps (2026-10-26): 1 receiving runs (the phone posts workouts, the hub keeps the runs); 2
  Runna's feed (next session, the planned week, the race date); 3 the hub's Running page and a
  Home card; 4 the Now panel's screens A, B and C; 5 D, the year's streets over the town's own
  streets from an OpenStreetMap extract on the NAS.
- Step 1 done 2026-10-26: `POST /api/runs/health` takes Health Auto Export's JSON (version 2:
  `{"data": {"workouts": [...]}}`) with the runs key as a bearer token (`running.key`, NAS-only
  `RUNS_KEY`; the phone is not same-origin, so the key stands in for the same-origin check).
  Only runs are kept ("run" in the workout's name), one row each by Health's id, so a run sent
  again replaces itself; distances, elevations and temperatures are kept in metres and degrees
  Celsius whatever the phone's units. The route (point by point: position, altitude, seconds
  from the start, speed) and the heart rate by the minute stay in SQLite on the NAS and are
  never logged. `/api/runs` lists the last runs, `/api/runs/{id}` gives one with the route
  thinned to 400 points, its splits per kilometre (worked out from the route) and its heart
  rate. Setup in docs/operations.md.
- Step 2 done 2026-10-26: Runna's Calendar Sync feed (`running.runna_feed`, NAS-only
  `RUNNA_ICS_URL`) is read hourly into the next nine weeks of sessions: each with its name,
  kind, distance in metres, Runna's expected time and its steps (warm-up, reps, cool-down),
  timed when the workout has a time of day; this week's planned distance per day; and the race
  (a session named "Race" or "Marathon", not one of race pace). `/api/runs/plan` served it
  until 2026-11-16 (removed, no client; the Running page and panels read the cache).
  Runna does not document its events: the format is the one seen in its feeds (`🏃 Threshold
  Intervals • 8km`), to be checked against the owner's own feed. The address is a secret: a
  failing feed is logged by its status only, never with the address httpx would put in its
  error.

- Step 3 done 2026-10-26: a Running page (`/running`, in the navigation) and a Home card, from
  `/api/runs/overview` (runs and plan together, also for the panel in step 4). The page: this
  week against the plan, the last four weeks against the four before, the streak (weeks in a row
  with 3 runs or more) and the year; the last run large, its route drawn on its own as light
  coloured by pace against the run's own range, with distance, pace, time, heart rate, climb and
  Runna's session of that day; the week as columns (the plan as glass, the runs poured in, each
  run's route in miniature); the next session as its shape (Runna's steps as blocks, as wide as
  they last and as tall as they are hard, the reps unrolled); the best efforts (the fastest 5
  km, 10 km and half inside any run, worked out from the route when it arrives; the longest
  run). The Home card shows on a day with a run or a session: live with today's session until it
  is run, calm with the run after. Not yet: the streets under the route (step 5); easy pace at a
  heart rate (an insight, later).
- Step 4 done 2026-10-26: the Now panel's run screens, as pieces after the countdown
  (`app/desk_running.py`, painted by `paint_run`, `paint_runweek` and `paint_session`). When
  (the owner's choice): A, the last run, on the day of a run and the day after; B, the week
  against the plan, every turn while there is a plan or a run this week; C, the next session, on
  the day before it and on the day until it is run. A: the distance in the clock's figures (the
  unit placed from the font's own glyph widths), pace, time, heart rate and climb, the route as
  light coloured by pace, and a light running the route on the panel (64 points of it in the
  answer, a lap of six seconds with a short tail, then a pause). B: the plan as glass columns,
  the runs poured in, each day's run in miniature above it. C: the session's name, distance and
  time, its blocks lit from above in a glass floor, and the first three steps. Checked on a
  board with made-up runs (PR screenshots never show a real route).
- Step 5 done 2026-10-26: your streets. Decided the same day: the hub fetches the town's streets
  itself, once, when asked in Settings, Running (one request to OpenStreetMap's public Overpass
  for a box round all the runs, with a margin, at most about 40 km across; the owner accepts
  that it tells Overpass the area the runs are in), and D shows on the Now panel every turn
  while there are runs this year, and on the Running page. Kept: only the shapes (roads by size,
  water, parks), no names or tags (`app/sources/streets.py`). D: the town at night, every route
  of the year added up as light so the streets run most glow from ember to white-hot, today's
  run traced on top with the panel's light running it (`app/paint_streets.py`). A gets the
  streets under its route, placed exactly as the route and the light are. The Running page has a
  "Your streets" card, painted by the hub (`/api/runs/streets/picture`).
- Areas, 2026-10-26: runs in another town would have pulled the one box away from both. Decided
  the same day: home area, others on request. Runs are grouped by place (within 15 km); home is
  the area with the most runs, over all time, and its streets are fetched as before. D and the
  Running page's card show home's runs only, with "+N runs elsewhere"; Settings lists the other
  areas found ("about 90 km north", runs, last run), each with its own fetch button; A shows a
  run over its own area's streets when they have been fetched. Streets fetched before areas are
  kept and serve whichever area they cover.
- The Running page's Last run card gets its area's streets under the route too (2026-10-26):
  the hub paints them alone on transparent for the card's own box (`/api/runs/{id}/streets`,
  `paint_streets.route_streets`), the card fades their edges; without them the route stands
  alone as before.
- COROS PACE 4 Pro (added 2026-12-14, to look into): the owner moves from the Apple Watch to a
  COROS PACE 4 Pro. Found on 2026-12-14:
  - COROS writes to Apple Health one way: workouts, distance, heart rate, energy, steps, sleep
    and resting heart rate, but by every source found no workout route and no HRV. Through
    Health Auto Export a COROS run still feeds the week (B), the streak, the load, the Home card
    and A's figures; the route on A, D's streets, the splits, the best efforts and the run's
    area (`place`) stay empty, and climb, temperature and humidity probably too. Runs kept from
    the Apple Watch are unaffected. Runna supports COROS, so Runna's feed (C) is unchanged.
  - COROS's self-service MCP (`https://mcp.coros.com/mcp`, since 2026-09): OAuth 2.0 for one
    user, no application, no webhooks (the hub polls); activities with laps, FIT files with the
    GPS track (50 a day), daily health (sleep, heart rate, HRV, resting heart rate, stress,
    weekly training load), fitness (VO2max, Running Fitness, race predictions, recovery,
    threshold pace and zones) and the training calendar. It can also write workouts and plans;
    the hub would not (Runna does). Its terms (caching, AI use) are still to be read in COROS's
    own articles ("Build on COROS MCP", "Connect Your COROS to AI"); they were not reachable on
    2026-12-14. Not used: the Partner API (only for established platforms), Strava's API (paid,
    7-day cache cap, no AI), the unofficial Training Hub scrapers (password, can break).
  - Draft steps, one each: 1 a COROS source (`sources/coros.py`): the owner connects COROS once
    in Settings, Running (OAuth; tokens in SQLite like `connectlife_auth`), the hub polls for new
    runs (every 15 minutes, say), fetches each run's FIT file once and keeps it as a run with
    its route, heart rate per second and laps, through the same table, bests and places as
    Health's runs; a run that also arrives from Health is one run (the same start and distance,
    `_same_run`), the COROS one kept as it has the route. Health Auto Export stays for the
    Apple Watch's history and as a fallback. 2 what the FIT file adds on the Running page and
    A: the real laps against Runna's steps (each rep's pace against its target), climb from the
    barometer, cadence, stride length and running power; time in heart-rate zones. 3 the
    insights planned above, now from COROS: its training load (acute against chronic) in place
    of the hub's own four-week comparison, easy pace at the same heart rate over time, and
    VO2max, Running Fitness and threshold pace as a slow trend. 4 recovery: last night's HRV
    against its baseline, resting heart rate, sleep and COROS's recovery, as a morning card on
    Home and the Now panel; the race prediction beside Runna's race date on C or the page.
  - Decided 2026-12-14: a FIT parser may be added (a new dependency); COROS and Health Auto
    Export stay side by side, as the Apple Watch is still worn now and then (about 1 run in
    100); the briefing may mention recovery, and Claude may see recovery, HRV, resting heart
    rate and sleep for its opening (an exception to "no heart rate goes to Anthropic" for these
    daily figures only; routes and a run's heart rate still never leave the hub).
  - Side by side (mockup `docs/hub-coros-mockup.html`, section 01): two workouts are one run
    when their times overlap by at least half of the shorter one (replaces the start-within-60 s
    and distance-within-1% match, which misses a run with both watches on); the richest copy
    wins (COROS's FIT, then a Health copy with a route, then one without) and the other copy's
    id is kept as an alias, so a resend never comes back as a second run; each run keeps its
    source and watch, shown as a chip on the Running page; laps, power and form show only where
    they exist, so an Apple Watch run looks as runs do today; daily figures (HRV, sleep,
    recovery, VO2max) come from COROS alone, and a night without it says so. Nothing changes
    until COROS is connected in Settings, Running.
  - Built before the watch arrives: against a made-up FIT file and COROS's documented answers,
    off until connected; the real answers are checked on the first day with the watch.
  - Options to choose from (mockup sections 02 to 05): the load source (the hub's own from each
    run's heart rate, recommended as it counts both watches, or COROS's, which misses Apple Watch
    runs); on the Now panel R recovery in the morning (R1 ring, R2 the night, R3 your range),
    L laps against Runna's targets after a session (L1 reps, L2 pace ribbon), T load (T1 fitness
    and fatigue, T2 dial), P race prediction while a race is planned (P1 closing in, or a line
    on C), and A with cadence and power for a COROS run; on the Running page tiles (recovered,
    load, VO2max, predicted race), last night, load, fitness, heart-rate zones, laps and form,
    and the watch chip; the Home card's morning line; and, each yes or no, a line on the Door
    panel, an ntfy message on a bad night before a hard session, and a read-only `running` MCP
    tool.
  - Chosen 2026-12-14: the hub's own load, worked out from each run's heart rate (both watches
    count), shown only as a Running page tile and on the Home card; no T screen. All three
    recovery screens (R1, R2, R3) join the Now panel's rotation from 05:00 to 10:00 after a
    night with the COROS on. Laps by session type: L1 after an interval session, L2 after a
    tempo or steady one. A shows cadence and power instead of time for a COROS run (an Apple
    Watch run keeps today's row). The Running page additions (tiles, last night, fitness trend,
    heart-rate zones, the laps table, the watch chip) and a read-only `running` MCP tool (runs,
    laps, load, recovery; no routes). Not now: P1 (and no prediction line on C; the predicted race
    time stays only as a page tile), the Door panel line, the bad-night ntfy message.
  - COROS's MCP, read 2026-12-14 (github.com/coroslab/COROS-MCP): OAuth discovery at
    `/.well-known/oauth-protected-resource`, dynamic client registration and the device flow
    (`/oauth2/device_authorization`), so the hub can sign in with a code shown in Settings and
    needs no redirect address; region hosts (`mcpeu.coros.com` for Europe); access tokens last
    30 days, refresh tokens 180 (renewed on each refresh); tools `querySportRecords` (answers as
    text), `getActivityDetail`, `queryActivityLapData`, `downloadActivityFitFiles` and
    `queryActivityFitFileDownloadUrls` (50 files per 24 hours between them), and the daily
    health and fitness tools. A COROS account without a watch is enough to sign in.
  - Step 1a done 2026-12-14: one run per run, whichever way it came (`runs.keep`): two
    workouts are one run when their times overlap by at least half of the shorter one; the
    copy with the most detail wins (COROS, then a route) and the other's id goes into
    `run_alias`, so it never comes back; each run keeps its `source` (health or coros) and
    `device`, also in the runs API. Health's runs behave as before.
  - Step 1b done 2026-12-14: a COROS FIT file becomes a run (`app/sources/coros_fit.py`, with
    fitdecode): the same fields as a Health run, its route from the file's positions, heart
    rate per record, the watch's laps (time, distance, heart rate, cadence, power and the
    step's intensity), and the run's cadence (steps a minute, twice FIT's strides) and power.
    The duration is the timer (pauses out), as Health's; the wrist's temperature is left out.
    Laps, cadence and power are kept with the run (`/api/runs/{id}` gives the laps); a Health
    run has none. Tests write their own small FIT files (`tests/fit_writer.py`).
  - Step 1c done 2026-12-14 (hub side; Settings comes in 1d): `app/sources/coros.py` signs in
    with a device code (OAuth discovery from `mcp.coros.com`, the hub registers itself once as a
    public client, a deliberate write to COROS; the owner enters the code on COROS's page),
    keeps the tokens in SQLite (`coros_state`) and renews them two days before they run out.
    Every 15 minutes it reads the activity list of today and the two days before, one day at a
    time, and downloads a day's FIT files only when that day's list changed (the list is only
    compared, never read; a still-running activity is looked at again), so the 50 files a day
    last; every run in them goes through `runs.keep`. The MCP is spoken as plain JSON-RPC over
    httpx (JSON or event-stream answers; FIT files embedded or as links). `/api/coros`: the
    state (also asks once whether the code was entered), `connect`, `check` and `disconnect`.
    A withdrawn sign-in shows "COROS asks to sign in again". Built against COROS's documentation
    and a fake COROS; the first real sign-in still has to confirm the registration's fields
    and the answers' shapes. First try, 2026-12-14: COROS's registration requires
    `redirect_uris` even for the device flow ("redirect_uris cannot be null"); the hub sends
    the loopback `http://127.0.0.1/coros`, which the device flow never uses. Second try: the
    registration was accepted but the device code answered 401; the hub now keeps the secret
    a registration may give and sends it as the registration says (basic or in the form), and
    a 401 names how the hub was registered (never the secret) and registers anew next time.
    Third try: "registered as none", so COROS gives a public client no device code; the hub
    now asks to be registered with a secret (`client_secret_basic`). Fourth try: COROS ignores
    that and still registers the hub as public ("registered as none"), so the device flow is
    out for self-registered clients.
  - Sign-in switched 2026-12-14 to the authorization code with PKCE, as Spotify's: Connect
    (`POST /api/coros/connect`) registers the hub with the address the button was pressed on
    as its return address (`{origin}/api/coros/callback`; again only when that address
    changes) and answers COROS's login address; COROS sends the browser back to the callback
    with a code, which the hub trades for tokens with its PKCE verifier (the started sign-in
    waits 15 minutes), then on to `/settings/running?coros=connected`. A refused or stopped
    sign-in keeps COROS's reason for Settings. The device code, its 10-second job and the
    waiting state are gone. Connect from the hub's ts.net address. First real sign-in and look
    worked the same day (no runs yet, no watch); the shapes of a real run's FIT files are
    still to be seen.
  - Step 2a done 2026-12-14 (the Running page): the last run shows its watch as a chip (the
    watch the FIT file names, else "Apple Health"), and for a COROS run a form row (cadence,
    stride length, power) and a Laps card: each lap's distance, time, pace, heart rate,
    cadence, stride and power, and when the watch followed Runna's session (one lap per step,
    a short last lap aside, `running.laps_against`) each rep's target pace and how far off it
    was (green within 5 s a km or faster, red slower). Runna's sessions of the week before today
    are kept (`Plan.recent`), so the day after a run its laps still meet their steps. An Apple
    Watch run looks as before. Heart-rate zones wait for the watch: COROS's MCP has no zone
    tool, so they may only be in its FIT files (decided 2026-12-14: zones later).
  - Step 2b done 2026-12-14: screen A's row for a COROS run is pace, heart rate, cadence (SPM)
    and power (WATTS), as in the mockup; with only one of cadence and power the climb fills the
    fourth place; an Apple Watch run keeps pace, time, heart rate and climb. Only the hub's
    labels change (`desk_running._stats`), the same four places, so no firmware change.
  - Step 3 decided 2026-12-15: the hub's load uses a resting heart rate from COROS's daily
    figures and the highest heart rate seen in a run over the past year as the maximum
    (nothing to enter; both watches count); COROS's fitness figures are read now with a
    forgiving reader and checked on the first real answers. In three parts: 3a the daily
    figures, 3b the tiles (load, VO2max, predicted race) and the Home card's load line, 3c the
    fitness trend and easy pace at the same heart rate.
  - Step 3a done 2026-12-15: every 3 hours the poll also asks COROS's
    `queryFitnessAssessmentOverview` and `queryRestingHeartRate` (since 2026-12-18 `queryEvoLab`
    and `queryDailyHealthData`, see below; free; a failing one is logged,
    not the poll's error) and keeps them by day in `coros_day` (`sources/coros_fitness.py`):
    resting heart rate, VO2max, running level, threshold pace and the predicted 5 km, 10 km,
    half and marathon. COROS documents no example answer, so the reader finds the figures by
    name in text or JSON (camelCase keys read as words); an answer it cannot read is logged
    by its shape with every digit masked. Settings, Running shows what was read.
  - Step 3b done 2026-12-15 (`app/running_load.py`): each run's load is its Banister TRIMP from
    its heart rate over time (each sample weighted by the time to the next, a pause counted as
    5 minutes at most; a run with only an average uses that), against COROS's newest resting
    heart rate (within 30 days) and the highest heart rate in a run over the past year. The
    load is the last 7 days against the 4 weeks' weekly average: under 0.8 "easing off", to 1.3
    "building", to 1.5 "high", above "too much too soon". No load without COROS's resting heart
    rate or with runs only in the last week; a run without heart rate is left out and counted.
    The Running page gets a second row of tiles (Load, VO2max and the predicted race, each
    with its change over six weeks; the race is Runna's race distance when COROS predicts it,
    else the half), each shown once its figures are in; the Home card adds "Load this week
    1,12, building".
  - Step 3c done 2026-12-15 (`app/running_trend.py`): a Fitness card on the Running page over
    the last 26 weeks: COROS's VO2max as each week's last figure, its newest threshold pace,
    and the hub's easy pace at one heart rate from both watches (outdoor runs of 3 km or more
    whose average is within 5 beats of the half year's first quartile of the runs' averages,
    to 5 beats; each week's median pace, faster drawn higher). Easy pace needs no COROS, so
    it shows from the Apple Watch's runs already; the card hides while there is nothing to draw.
  - Watch arrived 2026-12-15 (no run yet): COROS refused `downloadActivityFitFiles` for a day
    and that stopped the whole poll. A day COROS gives no files for is now logged with COROS's
    reason (digits masked) and skipped until its list changes; the other days and the daily
    figures still count, and a failing tool's reason shows in Settings.
  - First run 2026-12-18: the PACE 4 Pro's FIT file has a field whose size does not fit its
    type (a uint32 one byte long), and the strict reader dropped the whole file. Such a field
    is now read as bytes (fitdecode's own fallback; a wrong checksum still refuses the file),
    and `coros.READER` makes the hub look at the last three days once more after a reader
    change, as the old one had already marked that day seen.
  - Daily figures moved 2026-12-18: COROS's MCP no longer offered
    `queryFitnessAssessmentOverview` and `queryRestingHeartRate`, so the hub kept no figures
    after 2026-12-17. They now come from `queryEvoLab` (overview) and
    `queryDailyHealthData` (heart rate, 7 days), whose days stand as headings with the "Test
    RHR" line below; only that line counts as the day's resting heart rate.
  - Plan sessions from COROS 2026-12-19: once a plan run was done, Runna's feed showed it as
    the run itself ("Afternoon Run", a `COMPLETED_NON_PLAN_WORKOUT`), so the run was held
    against the wrong steps and the week lost its planned distance. Runna also puts its plan
    on the watch, and COROS keeps the planned session ("8km Easy Run") with Runna's own
    description. The COROS poll reads `queryTrainingSchedule` and `queryTrainingPlanDetails`
    hourly, a week back to a week ahead (`sources/coros_plan.py`, the `coros_plan` cache);
    the overview takes a day's sessions from Runna's feed, leaving its non-plan runs out, and
    from COROS for a day the feed has none for. Fixed 2026-12-23: COROS sends its text as one
    JSON string, which this reader did not undo, so it had kept no session at all; and a done
    day turns into a rest day in the plan's details, so its steps stay as read before.
  - Step 4 (the recovery screens R1 to R3), decided 2026-12-23: R1's ring shows last night's
    sleep score, as COROS's recovery is about training only and stood at 93 to 100% every day
    of the first week; recovery becomes a small figure. In three parts: 4a the data, 4b the
    hub's screens and painters, 4c the panel's firmware.
  - Step 4a done 2026-12-23: with each night the hub also keeps HRV's normal range and
    baseline (COROS gives them after some nights), the HRV through the main sleep, and
    recovery as it stood when the night came in. `querySleepHrv` is read for 7 days, its
    most, so earlier nights are filled in; R3's two weeks grow from there.
  - Step 4b done 2026-12-23: the hub makes the three screens for the Now panel, after the
    briefing, from 05:00 to 10:00 once the night's score is in (`app/desk_recovery.py`,
    painted by `app/paint_recovery.py`): `recovery` (R1), `slept` (R2: stages as layers of
    light, wake moments as sparks, HRV above) and `hrv` (R3: one to two weeks, as nights come
    in, on the range's glass band, with a sentence tied to today's session: a session with a
    pace to hold is a hard one). A night the watch was off shows none of them. The boards
    skip them until 4c adds the kinds to the firmware.
  - Step 4c built 2026-12-23: the firmware's pieces `recovery`, `slept` and `hrv`, turning
    after the briefing. On the night a small light walks through the stages in 13 seconds,
    from the hub's `path` (where each stage starts and its height), as the last run's light
    does along its route. Still to be seen on a board.
  - Visuals brought closer to the mockup 2026-12-15 (owner's choice): the tiles carry their
    word or six-week change beside the figure in colour; above the laps of a session that
    matched Runna's steps, each rep as a glowing capsule against its target lane (green on it,
    blue faster, amber slower; rests as dots); a Load card with fitness and fatigue over six
    weeks (Banister's 42- and 7-day averages of the daily load, drawn as three-day averages,
    the gap glowing amber where fatigue is above); the Fitness card's lines as smooth glowing
    curves with their caption on the chart (`TrendChart`).
  - Step 1d done 2026-12-14: a COROS card above the streets in Settings, Running
    (`CorosSettings.tsx`): Connect COROS (since the switch: to COROS's login and back), then when
    it last looked, the last new run and how many came from COROS, with Look for new runs and
    Disconnect; the hub's reason when something went wrong. Setup in docs/operations.md.

**M29. A better morning briefing** (added 2026-10-27)
- Why: the 06:30 digest is one dense paragraph, and at 07:00 "While you slept" repeats what it
  already said. Its facts are a flat list of strings, so Claude repeated an evening "tomorrow"
  disruption warning for the whole corridor (Amsterdam-Köln, Frankfurt) as if it were today's.
- Decided 2026-10-27: the hub builds the message in sections with exact figures (your day,
  house, markets, news, overnight); Claude writes only a short opening, plus the panel's line
  and four facts, on Sonnet (about $0.30 a month). The briefing takes over the overnight digest
  on the days it goes out. Claude may now see tickers and % moves for market notes; never
  amounts, and no calendar titles beyond the first event (the hub lists the agenda itself in
  Telegram). Telegram HTML: bold section headers, expandable blocks for the long parts; no
  emoji (2026-10-08).
- Step 1 (done 2026-10-27, `app/briefing.py`): fold "While you slept" into the briefing. At
  06:30 the briefing takes the messages held for its chat: an "Overnight" line counting them by
  severity, and one line per warning or error (template "Morning digest: overnight line"), and
  marks them digested once it is sent, so nothing more goes out at 07:00. Without a briefing
  (off, the cap, no answer, a failed send, weekends), or with a saved template that has no
  `{overnight}`, the 07:00 digest is as before; messages held between 06:30 and 07:00 still
  go in a small 07:00 digest.
- Step 2 (done 2026-10-27, `app/briefing.py`): the hub builds the sections, Claude writes the
  opening. Your day: the train (on time, late and when it leaves, a changed platform, skipped
  stops, or cancelled with the next direct train) and works or disruptions on its route in
  NS's own words, every event today (all-day ones first), the weather. House: open alerts
  first, then the backup, storage with pools over 90%, disks, updates since about 16:30,
  pinned images behind. Each a line "label · text" (template "Morning digest: section line").
  Sonnet (`ai.BRIEFING_MODEL`) gets the same lines as facts, with only the first event, and
  writes an opening of one or two sentences (at most 280 characters, kept as `paragraph` in
  `/api/briefing`), the panel's line and four facts. Train alerts stay out of House: the
  disruption that read "Tomorrow's trains on Utrecht-Arnhem, ..., Frankfurt" was an evening
  alert's title (NS's title names every stretch of the works; the route matching was right),
  so the train comes only from the morning's own check.
- Step 3 (done 2026-10-27, `briefing.markets`): Markets, built by the hub without AI, after
  Your day: the total with the last session's move (the same sum of the holdings' moves as the
  Portfolio report), best and worst holding with their move in % and euros, the indices, and
  every holding in a quote folded until tapped (`<blockquote expandable>`, template "Morning
  digest: holding"). Decided the same day: amounts are fine in the NAS alerts chat (only the
  owner is in it). Telegram allows no `<code>` or `<pre>` inside a quote, so the folded table
  does not line up in columns. Old figures get "figures from Mon 18:30"; without portfolio data
  the section is left out. Templates now take `<blockquote>` and `<blockquote expandable>`;
  an empty quote line drops out, and a section left out leaves one blank line, not two. The
  Settings preview shows quotes open.
- Step 4 (done 2026-10-27, `app/portfolio/notes.py`, switch "Market notes", off until switched
  on): why the big movers moved. Decided the same day: the two holdings that moved most in the
  last session, each by more than 1% either way. Haiku gets their ticker, Ghostfolio's name and
  move in % (never amounts), the indices' moves and every feed's headlines of the last 24 hours
  (at most 120, title and first line), and matches them itself (a ticker or company name alone
  misses "chipmaker" or Dutch headlines). One sentence per mover, from those only, or "No news
  in your feeds explains it." In the briefing's Markets section after the indices ("NVDA ·
  ..."), and under the table in the 08:30 and 18:30 Portfolio reports (template "Portfolio
  report: market note"). Each run asks again, as the headlines change; a few cents a month.
- Step 5 (done 2026-10-27, `briefing.news`): top news, after Markets: the first three stories
  of the hub's `headlines` cache, as News and Home show them ("top stories" when Grouped
  headlines is on, else "latest", the newest per group), each a linked title with its feed
  and how many others have it ("NOS and 2 more"), and Claude's sentence under it when there is
  one; no new AI call. Headlines older than 12 hours are left out, and only http(s) addresses
  are linked. Templates now take `<a href="{placeholder}">`: the address always comes from the
  hub (a typed one is refused), with quotes escaped inside it; link previews stay off.
- Step 6 (done 2026-10-27, `app/explain_open.py`, bot callback queries): one button under the
  briefing, "Explain warnings". Decided the same day: only that button (no Full portfolio,
  Status or Backup), and it widens the alert explainer past container alerts (2026-10-25). It
  shows only when House lists open warnings or errors and the "Alert explainer" switch is on.
  A tap is answered at once ("Asking Claude..."); Sonnet (with its server-side fallback) gets
  each open alert's title and text (redacted like the container logs), how long it has been
  open and the NAS's storage and memory, and the bot replies to the briefing with what each
  means and what to try (templates "Warnings explained", "... alert", "... nothing open"). A
  second tap on the same alerts is answered from the cache. Only taps from the two chats count;
  the bot now also asks Telegram for `callback_query` updates. M29 is complete.

**M30. Recipes** (added 2026-10-27; replaces Tandoor; mockup `docs/hub-recipes-mockup.html`)
- Why: Tandoor's interface does not suit the owner, on the phone least of all, and it has a lot
  the owner never uses (meal plans, shopping lists). Recipes are mostly written and changed with
  Claude, so the recipe as JSON is the real interface, and the hub only has to show and cook
  from it well. Replaces the Open item "Recipes" (2026-10-23): no Mealie or KitchenOwl.
- Decided 2026-10-27:
  - In the hub: a Recipes section in `web/`, the recipes in the collector's SQLite (so the
    nightly copy covers them). Only the owner uses it. Recipes are in Dutch; the interface stays
    English. No meal plans, no shopping list, no timers (the oven has its own), no panel screen,
    no AI in the hub for it: Claude is reached by copy and paste.
  - JSON only for editing: per recipe Copy JSON and Paste JSON (replace), a Paste JSON on the
    list that adds one recipe or an array, and Copy all, which puts the schema and every recipe
    as one compact block on the clipboard, for inspiration in a Claude chat. The hub checks
    pasted JSON against the schema and lists the errors by path; nothing is saved until it is
    valid.
  - Phases: each recipe has its own named phases ("Marinade", "Groente snijden", "Oven"), each
    `prep` or `cook`, and every prep phase comes before the first cook phase (the schema
    refuses otherwise). The recipe page draws a clear line between them: all prepped, now start
    the oven or the pan.
  - Ingredients sit with the step that uses them, and each says `pantry: true` (just check:
    spices, oil, salt) or false (to get). The page sums them per recipe into two lists, "To get"
    and "Check".
  - Photos: Tandoor's images come along, and a photo can be added from the phone; stored as
    small WebP like the headline pictures (Pillow, 900 px and a 240 px square).
  - Extras: scale servings, tags with filters. Not now: search by ingredient, a cooked log.
  - Navigation: Recipes gets a phone tab in place of Services (Services moves to More), and a
    new "Kitchen" group in the sidebar.
  - Tandoor stays until every recipe is in the hub and checked; then its stack goes.
- Schema `hub-recipe/1` (draft, to settle in step 1):
  ```json
  {
    "schema": "hub-recipe/1",
    "id": "kip-shoarma-uit-de-oven",
    "title": "Kip shoarma uit de oven",
    "intro": "Een korte zin over het gerecht.",
    "servings": 2,
    "tags": ["oven", "doordeweeks"],
    "source": null,
    "times": { "prep_min": 25, "cook_min": 30 },
    "phases": [
      { "name": "Marinade", "kind": "prep", "steps": [
        { "text": "Meng yoghurt, knoflook en de specerijen en schep de kip erdoor.",
          "ingredients": [
            { "name": "kippendijen", "amount": 500, "unit": "g", "note": "in reepjes", "pantry": false },
            { "name": "komijn", "amount": 1, "unit": "tl", "pantry": true } ] } ] },
      { "name": "Oven", "kind": "cook", "steps": [
        { "text": "Oven op 200 °C; kip 25 minuten in de oven.", "ingredients": [] } ] }
    ],
    "notes": null
  }
  ```
  `id` is a slug: pasting a recipe with an existing `id` replaces it (after a confirm), a new
  one adds it. `amount: null` is "naar smaak" and never scales; numbers inside a step's text do
  not scale either. Units are free text with the Dutch ones known for display (g, kg, ml, l,
  el, tl, snuf, teen, stuk). Photos are not in the JSON. A recipe imported from Tandoor carries
  `"needs_review": true` until a pasted version drops it.
- Step 0 (approved 2026-10-27): mockup `docs/hub-recipes-mockup.html` (list, recipe page, cook
  mode with an "All prepped" pause before the first cook phase, JSON in and out, a Tandoor
  import to review, the laptop layout). Approved as drawn: violet for prep and amber for cook, a
  letter tile for a recipe without a photo, the Check list always open, and a Next phase button
  in cook mode with the "All prepped" pause only before the first cook phase. Dark first like the hub, large type in cook mode,
  controls within thumb reach at the bottom.
- Step 1 (done 2026-10-27, `app/recipes/`): the schema as strict Pydantic models
  (`schema.py`: unknown fields and text where a number belongs are refused, tags lower-cased
  and without "#", the source only http(s), every prep phase before the first cook phase), and
  every fault as a path with a plain message ("phases[2]: "Saus" is a prep phase after a cook
  phase. Move it before "Oven"."). A `recipe` table (id, title, needs_review, the canonical
  JSON, created and updated, and the version before the last replace for one undo). Endpoints:
  `GET /api/recipes` (summaries by title with tags and times, tag counts, how many need
  review), `GET /api/recipes/{id}`, `GET /api/recipes/schema` and `/export` (Copy all: a short
  guide to how the owner cooks, the JSON schema and every recipe), `POST /api/recipes/check`
  (a paste's faults, or per recipe new, same, or a list of changes such as "kaneel: ¼ tl
  instead of ½ tl"), `POST /api/recipes/import` (one recipe, a list or Copy all's JSON; all or
  nothing, and replacing needs `replace` after the check was shown), `PUT /api/recipes/{id}`
  (replaces only that recipe), `POST /api/recipes/{id}/undo` and `DELETE /api/recipes/{id}`.
  Writes behind `same_origin_json`. The photo flag in the list comes with the photos (step 4).
- Step 2 (done 2026-10-27, `app/recipes/tandoor.py`, `photos.py`): the one-time Tandoor
  import, run by hand on the NAS (`python -m app.recipes.tandoor <export.zip>`, see
  docs/operations.md), so the hub needs no large upload endpoint. Tandoor's export (ten
  recipes) is a zip of zips, each with `recipe.json` and an image; its steps have no names. So
  each recipe converts to one cook phase "Bereiding", marked needs review: units tidied
  ("theelepel" to "tl", "teentjes" to "teen"), an amount of 0 is "naar smaak", keywords become
  tags, working and waiting time become prep and cook time, and foods in Tandoor's spice, oil and
  sauce categories are guessed as pantry (decided 2026-10-27). `--phased <file>` takes reworked
  versions by id instead: Claude Code phased all ten the same day from the export (prep first,
  Tandoor's texts kept, steps moved or split), for the owner to check before the import. Photos
  are stored here already (step 4 adds uploads): a WebP lead at most 900 px wide and a 240 px
  square in `recipe_photo`, served at `/api/recipes/{id}/photo/{lead|thumb}`, with a `photo`
  stamp in the list and the recipe for the address.
  The importer was removed on 2026-11-16 (dead code audit); it is in git history.
- Step 3 (done 2026-10-27, `web/src/pages/RecipesPage.tsx`, `components/recipes/`): the
  Recipes list, phone first. A row per recipe on the phone (a 88 px square photo, or the first
  letter on a dark tile), photo cards four across on a wide screen; prep time in violet and cook
  time in amber (`--color-cook`); tags and a "Needs review" pill. A title search (every word,
  accents ignored) and chips: All, each tag by how often it is used, and "Needs review" while any
  are left. Paste JSON and Copy all as buttons on a wide screen, in a menu on the phone. Paste
  JSON is a sheet (a dialog on a wide screen): the hub checks the JSON a moment after typing
  stops and shows its faults by path, or per recipe new, unchanged or what it replaces with the
  changes; Save sends it with `replace`, as the summary is the yes. Copy all copies `/export`
  through a ClipboardItem promise (Safari only copies inside the tap), with `writeText` and the
  old `execCommand` for plain http. Recipes is the fourth tab on the phone (Services moved to
  More) and has a Kitchen group in the sidebar; the command palette finds recipes by title or
  tag. The cards open `/recipes/{id}`, which step 4 builds.
- Step 4 (done 2026-10-27, `web/src/pages/RecipePage.tsx`, `components/recipes/RecipeParts.tsx`):
  the recipe page at `/recipes/{id}`. On the phone: photo, tags, title and intro, then prep and
  cook time and the persons stepper, "To get" (a list with amounts) and "Check" (the pantry as
  dashed chips), then the phases with the "All prepped, now the heat" line before the first cook
  phase. On a wide screen the photo, facts and ingredients sit in a column on the left, beside
  the title and the phases. Amounts scale with the persons: grams and millilitres rounded (to 5
  from 50 up) and kilos and litres from 1000, the rest as ½, ¼, ⅓ where close; "naar smaak"
  never scales, and an amount wins over "naar smaak" in the sums. The menu (Copy JSON also as a
  button on a wide screen): Copy JSON, Paste JSON (through `PUT`, refused for another recipe's
  JSON; a list of one or Copy all's JSON of one is accepted), Undo last paste (only while there
  is one), Add or Change photo (resized in the browser to 1800 px and sent as JSON to
  `PUT /api/recipes/{id}/photo`), and Delete, which asks once more in place and returns to the
  list with a note. A recipe that needs review has a "Not in phases yet" banner with Copy with
  prompt (the format's guide, a request to rework it into phases, and the JSON) and Paste JSON.
  Cook mode (step 5) gets its button then.
- Step 5 (done 2026-10-27, `web/src/pages/CookPage.tsx`, `components/recipes/CookParts.tsx`,
  `lib/cookProgress.ts`): cook mode at `/recipes/{id}/cook?persons=n`, opened with Cook (a
  button on a wide screen, a sticky "Cook · screen stays on" above the tab bar on the phone). It
  covers the whole hub, tab bar included (rendered into the body: the page area's view-transition
  name makes it a stacking context no z-index gets out of). The screen is kept on with the Wake
  Lock API, asked again whenever the page comes back ("Screen on", or "Screen may sleep"). One
  phase at a time, "Prep 1 of 3" in violet and "Cook 1 of 2" in amber, with a bar per phase
  filled as far as its steps are ticked. Each step is a card with large text, the amounts for the
  persons, and a big tick; the first open step is lit, later ones dimmed; a ticked step folds to
  one struck-through line, and a tap unticks it. Next phase and Previous phase; between the last
  prep phase and the first cook phase the "All prepped" pause lists the prep phases (steps left
  unticked in amber) and the first cook step, with Start cooking (a new amber `heat` button) and
  Back to prep. Done and Close (or Escape) return to the recipe with its persons. The ticks and
  the place are kept per recipe in localStorage for the day and the recipe's version; another
  day or a new paste starts over, and other days are dropped when saving.
- Step 6 (done 2026-10-27, nas-docker and the hub): Tandoor retired, once all ten recipes were
  in the hub with their photos (pasted through Paste JSON, photos added per recipe, instead of
  the import command). nas-docker: the stack's compose file and `.env.example` gone, Tandoor out
  of `host-jobs/dump-databases.sh` and of `tailscale/serve.json` (port 18090), and out of
  README, OVERVIEW, RECOVERY and the emergency pages; README and RECOVERY say where its last
  dump, the export zip and the old folder are kept (`/volume3/backups/tandoor-final`). The hub:
  the Backups page and the dump alert now list only the databases the newest dump run did, so
  a database taken out of the job drops out instead of raising "No good dump" every night
  after (`sources/dumps.summarise`); the example catalog entry and two stale notes gone. On the
  NAS, by the owner: keep the dump and export, stop the stack, pull, move the old folder,
  restart `tailscale`, and remove the Uptime Kuma monitor and the Tandoor tile. M30 is complete.

**M31. Notifications through ntfy** (added 2026-11-02)
- Why: Telegram is the household's chat app, so the hub's messages sit between personal chats,
  and its banner can't be made to look like the hub's. Telegram's servers also read every
  message (bot chats are not end-to-end encrypted). A native iOS app was weighed and kept for
  later: its gains over ntfy (an avatar per sender, a custom long-press view, the text readable
  with the NAS down) don't justify the upkeep before ntfy has been tried.
- What ntfy's iOS app (1.7.0, read from its source 2026-11-02) does with the banner: the title
  with emoji tags in front, the body as plain text (no markdown on iOS), an image thumbnail
  (big on long-press), one stack per topic, priority 1 and 2 quiet, 3 normal, 4 Time Sensitive,
  5 Critical, and a click URL. Not on iOS: markdown, an icon per message, updating a sent
  message. The NAS's ntfy sends ntfy.sh only the message id and a hash of the topic; the phone
  then fetches the text from the NAS, so with the NAS out of reach the banner says "New message".
- Decided 2026-11-02:
  - ntfy carries everything; Telegram only gets a message when sending to ntfy fails (no answer
    or an error), then as today (HTML, held in quiet hours, the 07:00 digest). The bot keeps
    running for that. A switch in Settings, Alerts turns ntfy off again.
  - One topic per category (`hub-backup`, `hub-updates`, ..., `hub-briefing`), so one stack per
    category on the phone. The `routing` to the two chats stays for the Telegram fallback.
  - Instant delivery through ntfy.sh (`upstream-base-url`): only the id and the topic hash leave.
  - Priorities: errors 4 (Time Sensitive, not Critical), everything else 3, and 2 (quiet, no
    sound) between 23:00 and 07:00 instead of being held. No 07:00 digest for ntfy; the morning
    briefing at 06:30 arrives quietly.
  - One colour dot per severity in front of the title (ntfy tags `red_circle`,
    `orange_circle`, `green_circle`, `white_circle`), in place of the bold ERROR, WARNING, OK,
    INFO. No other emoji; Telegram keeps the bold word (2026-10-08).
  - The message texts stay one template each (M11); the hub turns the HTML into plain text
    for ntfy. Tables and long parts move into a picture and onto the message's page.
  - Pictures painted by the hub as the banner thumbnail from the start: the morning briefing,
    the Portfolio report and alerts with a figure (disk and pool usage and the like).
  - No interaction on ntfy: no action buttons, no explainer reply, no "Explain warnings". The
    explanation moves to the message's page.
  - A tap opens the message's own hub page, `/alerts/{id}`, for 7 days: the full message, its
    picture, whether the problem is still open or since when it is resolved, earlier messages of
    the same rule or source, an Explain button (when the Alert explainer is on) and links onward
    (Dozzle for a container, Scrutiny for a disk, Ghostfolio for the portfolio, ...). After 7
    days the page says the message has expired and links to the Alerts page; the message stays
    in the log.
  - ntfy in its own stack in nas-docker, published on Tailscale only, so it keeps running while
    the hub stack restarts. Uptime Kuma's direct line (hub down, backup heartbeat) moves from
    Telegram to ntfy, through Uptime Kuma's own ntfy notifier. Accepted: with the whole NAS down,
    nothing arrives.
- Step 1 (nas-docker, the owner on the NAS): the ntfy stack. `binwiederhier/ntfy` pinned to an
  exact version (v2.37.0, released 2026-11-02), whose image has the GitHub source label, so the
  pinned-images check covers it. It runs as 1000 and serves no web app. A persistent `cache-file`, `cache-duration` and
  `attachment-expiry-duration` of 7 days, `auth-file` with `auth-default-access: deny-all`, a
  `hub` user that may only write `hub-*` and a `phone` user that may only read them, each with a
  token, `upstream-base-url: https://ntfy.sh`, and `base-url` the Tailscale HTTPS address
  (through `tailscale/serve.json`). An Uptime Kuma monitor on `/v1/health`. On the iPhone: the
  ntfy app, the server added with the `phone` user, one subscription per topic. The hub gets
  `ntfy: {url, token: ${NTFY_TOKEN}}` in `config.yaml` (the example) and `.env.example`.
- Step 2 (done 2026-11-02, `app/alerts/ntfy.py`, `app/alerts/core.py`): the sender. A small
  client like `telegram.py` (JSON publishing, the token only in a header and never logged,
  failures reduced to a short reason), and `notify()` sending to ntfy first: topic
  `hub-<category>`, the dot, the priority, and a tap to the hub's Alerts page (`hub.url`) until
  the message page exists. The text is the template's plain text without its title line (tags
  dropped, links as their text, at most 4,000 bytes); decided the same day: tables and folded
  quotes stay as plain lines until the pictures replace them. A title alone goes as the text
  under the category's name. Telegram gets a message only when ntfy fails, and the log says
  why; replies to a Telegram message (the bot, the explainers) stay on Telegram, and the alert
  explainer skips messages that went through ntfy. Decided the same day: ntfy is on as soon as
  `NTFY_TOKEN` and the `ntfy:` block are set, with a switch in Settings, Alerts (Delivery) to go
  back to Telegram only. Priorities: errors 4; in quiet hours 2 and the new status `quiet`
  instead of held, except what is sent through quiet hours on purpose (the train, a typed message,
  a template test: 3); the briefing comes at 2. Decided the same day: the briefing's Overnight
  section also counts what ntfy delivered silently in the 12 hours before it. The log gets
  `channel` and `ntfy_id` (older rows: telegram), and the message log says "Sent to your phone
  (ntfy)", "Sent silently ...", or which chat Telegram used and why. The template editor shows
  the phone's banner (title without the level, the dot, four lines) under the Telegram preview
  while ntfy is on. Tested against a real ntfy v2.37.0.
- Step 3 (done 2026-11-02, `app/alerts/page.py`, `web/src/pages/AlertMessagePage.tsx`; mockup
  `docs/hub-alert-page-mockup.html`): the message page `/alerts/{id}`. `notify()` logs a message
  before sending it (status `sending`), so the tap leads to its page; the log keeps the
  message's Telegram HTML and, for a rule, its incident key (both the opening and the Resolved
  message). `GET /api/alerts/messages/{id}`: the message, its incident's state (open since, or
  resolved at and after how long), the same incident's or else the same source's messages of
  the last 7 days, links onward (a container's logs in Dozzle and the Docker page, the NAS,
  Backups, Portfolio and Ghostfolio, Uptime Kuma, ...; services are resolved in the browser from
  the catalog), and the kept explanation; after 7 days only `expired`, and 404 for no such
  message. `POST /api/alerts/messages/{id}/explain` (`same_origin_json`): decided the same day,
  for warnings and errors only, with the Alert explainer on; Sonnet gets what "Explain warnings"
  gets for one alert, and the answer is kept with the message (409 with the reason otherwise).
  The page: the meta line, the title, the state strip (refreshed every 30 s), the full message,
  Explain or the kept explanation, the links, Earlier, and how it was delivered and until when it
  stays; on a wide screen in two columns. The message log links each title to its page for 7
  days, and names every sender (Briefing, Pinned images, GitHub mirror, ...).
- Step 4 (done 2026-11-02, `app/paint_notify.py`, `app/alerts/pictures.py`): the pictures.
  Decided the same day: real samples painted by the painter instead of an HTML mockup, approved
  before wiring; pictures go to ntfy as an upload (ntfy keeps them 7 days and the phone fetches
  them with its own login), and the hub keeps its own copy for the message's page
  (`alert_picture`, dropped after 8 days; `GET /api/alerts/messages/{id}/picture`). 1200 x 800
  JPEG (80 to 95 kB), dark, lit in the message's colour, Instrument Sans (copied from the panels
  into the collector with its OFL); the one figure that matters sits in the middle square,
  which iOS keeps for the banner's thumbnail. Percentages only, never amounts: a lock screen is
  seen by anyone nearby. Disk space: the pool's % and space left over its last 30 days (the
  daily `storage_sample`) against the limit; storage box: a gauge with the limit (no history);
  portfolio move: the day's % and the four biggest movers as bars; Portfolio report: the day
  and every holding (at most 8) as bars, the indices below; morning briefing: this morning's
  train as the headline (the weather without one), and tiles for the portfolio's %, how many
  events today and the house's open alerts. `notify(picture=...)` paints once when sending; a
  picture that fails is logged and the message goes without. With a picture, ntfy gets the
  message as a PUT with its title and text as RFC 2047 encoded words (ntfy decodes them); tried
  against ntfy v2.37.0 with UTF-8, line breaks and 2.8 kB of text. Telegram, as the fallback,
  gets no pictures. The message page shows the picture at the top of the message.
- Step 5 (done 2026-11-02, nas-docker, docs): Uptime Kuma's direct line moves to ntfy, with
  a user of its own that may only publish to `hub-uptime` (decided the same day, instead of the
  hub's token); its Telegram notification is removed once ntfy's Test reaches the phone (the
  owner, in Kuma's UI). nas-docker: README (ntfy, the Kuma notification's fields, Alerts),
  RECOVERY (ntfy in the start order, Kuma's direct line), OVERVIEW, the emergency sheets (the
  ntfy app after a lost phone; Telegram as the fallback) and the comments that said Telegram;
  its CLAUDE.md has the gotcha that ntfy will not start while an access rule names a user its
  `.env` lacks. Here: `docs/operations.md` and README. M31 is complete.
- Not in M31: a native iOS app (looked at again if ntfy's banner falls short), removing
  Telegram, ntfy for anyone but the owner.

**M32. Door panel** (added 2026-11-03)
- Why: a panel by the front door for the owner and partner, a look at the day just before
  leaving. No fourth board: one of the three desk panels moves there. The board hangs from the
  socket by the door on a USB-C charger plug in a printed shell (a remix of the "Modular IoT
  Wall-Plug (EU+USA) Case" on Printables, made to hold the 86.5 mm board), USB-C at the bottom.
- Decided 2026-11-03:
  - The Home board becomes the Door panel; Home's screens (lights, air, laundry, Apple devices,
    photo, art, Now Playing, music) join House at the desk. Now stays as it is. House and Home
    together answer about 15 kB, inside the boards' 32 kB.
  - House's order when several things want the screen: an ERROR takeover, then a running
    pipeline (alone), then, with every living room light off, only the light controls (as Home
    did); otherwise it turns through all its screens. Now Playing no longer holds the panel
    while music plays: it is one screen in the rotation (replaces the 2026-10-21 rule).
    Changed 2026-12-14: the Lights screen is gone, so with every light off House turns through
    its screens as usual (still dimmed).
  - The Door panel shows one calm today view and does not rotate: the clock, today's events from
    the shown calendars (both partners' ones), birthdays today and in the next 7 days, and the
    weather to go out (rain in the next two hours, the temperature now and tonight, wind
    strength and direction for cycling, from Open-Meteo). No train: its ntfy message and the
    hub's page are enough.
  - No ERROR takeover on the Door panel (narrows the 2026-10-22 rule to the two desk panels).
  - Birthdays from iCloud Contacts over CardDAV (`contacts.icloud.com`), read-only, with the
    app-specific password already in `.env`. iCloud's Birthdays calendar is made from Contacts
    on the devices and is not served over CalDAV, so the calendar source cannot see it. Only the
    owner's contacts, unless the partner shares hers. Names are personal data: served to the hub
    and the panel, never logged. The hub mirrors the panel with a Birthdays card on Home.
  - The picture turned 180° on the Door board: a per-board "Upside down" switch in Settings,
    Desk panels. The hub sends it with the board's answer; the board keeps it in NVS and
    restarts to apply it, as the LVGL adapter only takes its rotation at start-up (270° instead
    of 90°, touch turned to match). Every board keeps running the same firmware.
- Decided 2026-11-04 (replaces the calendar and the layout above):
  - Reminders in the hub instead of the calendar on the Door panel; the calendar stays on the
    Now panel and Home. A reminder has a title, a date and an optional time, and repeats never,
    every N days or weeks, weekly on chosen days, monthly on a day (or the last day), or yearly.
    Each reminder chooses its ntfy notification: none, at its time (08:00 without one), an hour
    before, or the evening before at 20:00; to the owner only, on a new `hub-reminders` topic.
    Ticked off only in the hub (the occurrence, not the series). A Reminders page in the
    navigation to add, edit, tick off and delete, and a Reminders card on Home that mirrors the
    panel. Kept in SQLite; titles are personal data, never logged.
  - The Door panel's layout (mockups 2026-11-04): the clock and date large at the top left, the
    temperature now and tonight's low at the top right; under it the rain over the next two
    hours, leading with a countdown ("Dry for 28 min, then rain until 09:25", or "Rain now, dry
    at 09:25") over five-minute bars, with times at the spell's edges only (labels never
    overlap; the axis ends drop out when they would), or one quiet "Dry for the next 2 hours"
    line; then two columns: today's open reminders on the left, the birthdays (today and the
    next 7 days) on the right; the wind on the bottom line.
  - The Door panel dims with the living room lights like the desk panels.
- Steps, each with its tests and commit: (1) the merged House rules and the `door` panel in the
  hub; (2) birthdays over CardDAV and the hub card; (3) reminders in the hub (store, API, page,
  Home card, ntfy); (4) the Door screen on the panel, with its painted background; (5) the
  Upside down switch.
- Built 2026-11-04 (hub, steps 1 and 2): House carries Home's screens with the order above, the
  `door` panel shows the clock and calendar until its today view comes, and a board on `home`
  moves to `door` when the hub starts. Birthdays (`app/sources/birthdays.py`): every address
  book's cards listed (PROPFIND) and fetched in batches of 100 (addressbook-multiget), every 6
  hours; only a name and a date leave each card, and the week ahead is worked out when asked
  (`/api/birthdays`). Apple's 1604 year means no year; 29 February counts as the 28th in other
  years. A Birthdays card on Home, always shown (also with nobody this week), live on a day with
  one, with the age they turn when the year is known.
- Built 2026-11-04 (hub, step 3): reminders in `app/reminders.py` (tables `reminder`,
  `reminder_done`, `reminder_sent`) and `/api/reminders`; a monthly day past the month's end
  falls on its last day; the ntfy message goes out in the minute it is due (category
  `reminders`, topic `hub-reminders`), each once, not for a day ticked off, and not when it is
  more than two hours late (the hub was down). The Reminders page (Today with ticks, the form,
  every reminder with its next day) and a Reminders card on Home, shown on a day with some and
  live while one is open.
- Built 2026-11-04 (step 4, tried on the Door board through a pass-through hub): the hub's `door` screen
  (`app/desk_door.py`) and its painted background (`app/paint_door.py`: the violet corner by
  the part of the day, blue behind the rain while it comes, rose on a birthday); the Door panel
  no longer rotates. The panel (`screen_door.c`, `desk_door.c`) words the rain on its own clock
  from the spell's start and end, labels only those two under the bars (and "Now" and "+2 h"
  where they do not touch them), shows up to five open reminders and four birthdays. Rain
  points that have passed are left out (Buienradar's answer starts a few minutes back).
- Built 2026-11-04 (step 5, tried on the Door board): the per-board Upside down switch in
  Settings, Desk panels (`desk_board.upside_down`, `PUT /api/settings/desk-boards/<mac>/upside-down`);
  every board answer carries `upside_down`; the board keeps it in NVS (`flip`), restarts once
  when it changes, and starts with the LVGL adapter at 270° and touch mirrored in y instead of
  90° and x. Checked by eye and with taps logged in both corners. M32 is built; the screen
  review (below) is next.
- To settle while building: the shell's fit on the real charger and socket.
- Decided 2026-11-04 (the screen review after the merge): off the desk panels, their code
  deleted: on Now the sky (the Clock paints the same horizon), the year, your week and the
  running session; on House the orbit clock, the art of the day and Media. The hub's own pages
  keep the week (Weather) and the session (Running). Now turns through about 7 screens a round
  and House about 14, at 15 s each. The panels' picture slots 9 and 10 (Media's posters) are
  free.
- Decided 2026-11-11 (the board now hangs on the wall; Door changes are tried on a desk
  panel): the reminders show four at a time and turn every 8 s with a short fade, dots by
  the header (the hub sends up to 12, "and N more" past that); the weather fades to grey
  with "weather as of 08:12" on the bottom line once it is over 20 minutes old (`weather_at`,
  so a hub that stops answering shows too); rain bars that have passed drop off on the
  panel's own clock.

**M33. MCP server** (added 2026-11-12)
- Why: the hub already knows the state of the house; an MCP server lets Claude ask it. First for
  Claude Code sessions on the Mac (developing the hub and nas-docker with live data instead of
  guesses), then for the hub's own Ask (M35). The first step of turning the hub into the
  household's assistant: text first, no voice output.
- Decided 2026-11-12:
  - Inside the collector (same process, same stores and caches), streamable HTTP at `/mcp`
    through Caddy, on the LAN and Tailscale only like the rest of the hub. Never through
    cloudflared, so the Claude phone app and claude.ai cannot reach it (accepted: on the phone,
    M35's chat page and Shortcut are enough).
  - The official `mcp` Python SDK (approved 2026-11-12; look up the latest version when adding
    it).
  - Read-only house tools first: train, calendar (titles and times only), weather and
    rain, NAS health, backups and dumps, Docker, media queue, laundry, air, alerts, reminders,
    service and outside status. Write tools (lights, music, reminders, a test send) come later,
    each behind a token, and stay unapproved in Claude Code's permissions.
  - What a tool returns is what leaves the house (it goes into the prompt), so each tool returns
    the least that answers: portfolio as percentages only, no amounts; no email addresses,
    attendees, notes, message bodies or Paperless text; names are personal data, never logged.
  - News tools return headlines and links only, never article text, so a page cannot talk to a
    session that also holds write tools.
  - The MCP address goes in the owner's user-level Claude config, never in a `.mcp.json` in this
    public repo.
- Steps, each with its tests and commit: (1) the server at `/mcp` with two or three tools and
  Claude Code connected; (2) the rest of the read-only house tools; (3) the write tools with
  their token.
- Built 2026-11-12 (step 1): `app/mcp_server.py` with `mcp` 2.3.0, routed at `/mcp` in the
  collector and through Caddy. Stateless and plain JSON (no event stream). Three read-only tools,
  `train`, `backups` and `nas`, each the cached payload trimmed (no stop times, no run list, no
  network history); nothing cached yet is an answer saying so, not an error. The read-only tools
  need no token, like `/api`. Any request with an Origin header gets a 403 (no browser needs
  `/mcp`), in place of the SDK's Host check, which would need every name the hub answers on.
  Added to Claude Code with `claude mcp add` at user level (docs/operations.md).
- Built 2026-11-12 (step 2): what each tool returns moved to `app/mcp_house.py`; twelve more
  read-only tools: `calendar` (title, start, end, all day, no calendar names; `start` and
  `days`, up to 31: today and tomorrow from the cache, any other range read from iCloud on the
  spot with `agenda.days`), `weather` (now and the next two hours, no station), `forecast` (the
  7 days by the hour, or one day; the forecast now also asks Open-Meteo for the expected rain
  in mm per hour and per day), `air` and `laundry` (no history, no ids), `reminders` (per day
  from `start` for `days`, up to 92, with ticks, and each reminder's next day), `docker`
  (memory in MB), `media` (no posters or ids), `services` (name, description, status,
  container, port, path or URL, live figures), `websites`, `outside_services` (each incident's
  latest update) and `alerts` (the newest messages, 20 by default and at most 50, optionally
  one category, without chat ids or HTML, plus the open incidents). A wrong date is a tool
  error that says how to write it. Tried on the NAS's live answers: each under 13 kB.
- Decided 2026-11-12 (step 3): write tools for the lights, music, reminders and a test message,
  behind one bearer token (`MCP_WRITE_TOKEN`, NAS-only, `mcp.write_token` in the config).
- Built 2026-11-12 (step 3): two servers behind `/mcp`. A request without `Authorization`
  goes to the read-only one; with the right `Bearer` token to one that also has the write
  tools (`app/mcp_writes.py`), so without the token they do not even show; a wrong token, or
  any token while none is set, is a 401. Two more read tools for them: `lights` (the groups
  with their ids, from the cache) and `music` (what plays, devices, favourites; asks Spotify
  like the Music page). Write tools: `lights_room`, `lights_change` (group, on, brightness,
  kelvin), `music_control` (play, pause, next, previous), `music_volume`,
  `music_play_favourite`, `add_reminder` (one-off, with time and notification),
  `tick_reminder` (one day, ticked or not) and `send_test_message` (category "Sent from the
  hub", also in quiet hours). Each goes through the same function as the hub's own page.
  Reminders now carry their id in the `reminders` tool.

**M34. Developer tools over MCP** (added 2026-11-12)
- Why: tools for Claude Code sessions that work on the hub, the panels and nas-docker.
- Planned tools:
  - `source_sample(name)`: a source's live payload, redacted like its tool, to build on real
    shapes.
  - `job_status`: each scheduler job's last run, result and last error.
  - `hub_logs(since, level)`: the collector's recent log lines (already free of personal data).
  - `deployed_version`: the commit and image the NAS runs against `main` ("is my change live?").
  - `panel_screenshot(board)`: what a desk panel shows, with what `panels/tools` already does.
  - `container_logs(name, lines)`: through the read-only Docker access the hub already has.
  - `compose_drift`: the NAS's `/volume1/docker` against nas-docker `main`. Needs a read-only view
    of that folder in the collector, which it does not have today; settle or drop.
- Read-only, no container actions (Dockge stays the place for those).
- Decided 2026-11-12: `container_logs` for any container, redacted like the alert explainer's
  logs; `source_sample` with values, but the personal sources (and any source not on its list)
  by shape only; `panel_state` instead of `panel_screenshot` (a screenshot needs USB from the
  Mac); `compose_drift` dropped (it would need every stack's `.env` inside the hub).
- Built 2026-11-12 (`app/mcp_dev.py`, on both MCP servers): `source_sample` (without a key,
  every cache key with its age and size; lists cut to 3, long text cut short), `job_status`
  (every scheduled job's trigger, next and last run, and whether its last refresh worked, the
  error by class only; the scheduler now keeps these in memory), `hub_logs` (the collector's
  last 1000 records from INFO up, kept in memory by `app/logbuffer.py`, redacted when read),
  `container_logs` (up to 200 lines), `deployed_version` (the hub's two containers with the
  commit their image was built from, and home_kiosk's latest CI run from the Pipelines
  source; CI now labels both images with `org.opencontainers.image.revision`, so images
  built before that show none) and `panel_state` (each board, and the screens the hub would
  send it now by kind, with the answer's size against the board's room).
- 2026-11-16: the developer tools move to the server behind the write token only (security
  audit): logs and raw payloads say more than the house's tools, and the hub has no login.

**M35. Ask the hub** (added 2026-11-12)
- Why: ask the house a question in words, on the laptop or the phone, without the Claude app.
- Decided 2026-11-12:
  - One chat endpoint in the hub that runs Claude with M33's tools, through `ai.py`'s `ask()`
    path: the monthly cap, usage in `ai_usage`, nothing logged. Haiku by default (about a
    quarter of a cent for a question with three tool calls).
  - A chat page in the hub is the way in, on the laptop and the phone. Also an Apple Shortcut
    "Ask the hub" (dictation in, the answer as text, over Tailscale) on the same endpoint. Voice
    in only through the Shortcut; no spoken answers. Not in Telegram: the bot keeps its
    commands only (the 2026-10-23 decision against `/ask` stands).
  - The owner only for now; the partner is not a user yet.
  - Writes (lights, a reminder) ask for a confirm before they happen.
- Decided 2026-11-12 (before building): a short conversation per chat, kept in the browser
  only (follow-ups work; New chat or a reload clears it; nothing stored on the NAS); Haiku 5.5;
  the monthly AI cap goes from EUR 5 to EUR 10, shared with the other AI features; changes
  (lights, music, reminders) through the chat, each behind a Confirm on the page. Mockup
  `docs/hub-ask-mockup.html`.
- Built 2026-11-12 (step 1, the hub's side): `app/ask.py` and `POST /api/ask` (same-origin
  JSON; the page sends the conversation, the last 20 messages count). Haiku with the house
  tools, called in-process on the MCP servers (not the developer tools, not the test
  message), up to 8 tool rounds. A write tool call is not run: it comes back as a proposal
  with a title and a line in the hub's words ("Dim the Spots to 40%", "now at 80%"), and
  `POST /api/ask/confirm` runs it after the owner's Confirm, through the write tool itself.
  Every call is recorded as AI feature "ask" (its own switch in Settings, AI, off until
  switched on); the cap's default is now EUR 10 (`ai.cap_eur`). Next: the Ask page.
- Built 2026-11-12 (step 2, the page): `/ask`, under Home in the sidebar and a bottom tab on
  the phone (Portfolio moved into More). Suggestions while empty; the answer with **bold** and
  "- " lists (no HTML), the tools it used as chips, and a card per change with Confirm and
  Cancel (Doing it, Done, Cancelled, or the hub's reason with Try again); a card's outcome goes
  along with the next question. The month's spend against the cap in the header, New chat,
  Enter to send. While Ask is switched off (or there is no key) the page says so and links to
  Settings, AI. The Shortcut is documented in docs/operations.md, not built.

**M36. 3D printer** (added 2026-11-12)
- Why: a Bambu Lab P2S (with the filament buffer, no AMS) is coming; the hub shows and reports
  on it.
- Decided 2026-11-12: read-only. The printer stays in normal (cloud) mode so Bambu Handy and
  the cloud keep working; no LAN-only mode, no Developer Mode, no printing from the hub. The hub
  reads the printer's status over its local MQTT (reported to keep working read-only outside
  Developer Mode; check on the real printer first). An MQTT client (`aiomqtt` or `paho-mqtt`,
  approved 2026-11-12; latest version when adding it).
- Planned: a Printer card on Home and a House panel screen while a print runs (job, progress,
  time left, layer, temperatures); ntfy on done, failed, paused or filament run out, with the
  camera's snapshot when the printer serves one; a print history; an MCP tool for the status.
- To settle while building: what the P2S answers without Developer Mode (status, camera); where
  the access code lives (NAS-only `.env`).

**M37. Todos** (added 2026-11-18)
- Why: a todo list beside the reminders. A reminder belongs to a day; a todo stays until it is
  done. Seen on Home and the Now panel, with one message a day of what is still open, and
  something Claude can add to and tick off.
- Decided 2026-11-18:
  - A todo has a title (1 to 120 characters), and optionally a short note (up to 500), a due
    date and a High flag. No lists or categories, no repeats (that is what reminders are for),
    no times. At most 500 open todos.
  - Ticking a todo off removes it at once; the hub offers Undo for a few seconds, which adds it
    back. No Done list and no history.
  - Order everywhere: High first, then by due date (overdue and today on top, no date last),
    then oldest first. An overdue todo is marked, and so is one due today.
  - A Todos page in the navigation beside Reminders (and the command palette): add, edit and
    tick off (which is the delete: no separate delete button). A Todos card on Home, shown while any is open and live while one is
    overdue or due today: the first five with a tick each, "and N more", a link to the page.
  - One ntfy message a day with the open todos, on a new `hub-todos` topic (category `todos`),
    to the owner only, every day of the week, at a time set in Settings, Todos (08:00 until
    changed). Not sent when nothing is open. The title counts them ("4 open todos, 1 overdue"),
    the body lists the first five titles; a tap opens the message's page (M31), which links
    to the Todos page. Quiet hours deliver it silently, as every message. Not in the morning
    briefing.
  - A Todos screen on the Now panel, read-only: in the rotation while any is open, after the
    calendar; up to 12 todos, four large rows a page turning every 8 s like the Door panel's
    reminders (chosen 2026-11-18), with High and the due word, "and N more" past the twelve;
    ticking off stays in the hub. A small payload (titles only, no notes).
  - Claude: the MCP server gets `todos` (read, with notes and due dates), `add_todo` and
    `tick_todo` (writes); Ask may propose `add_todo` and `tick_todo`, each behind the owner's
    Confirm (M35). Editing and deleting stay in the hub.
  - Kept in SQLite; titles and notes are personal data, served to the hub, the panel and the
    MCP tools, never logged.
- Steps, each with its tests and commit: (1) the store and `/api/todos`; (2) the Todos page,
  the Home card and the palette entry; (3) Settings, Todos and the daily ntfy message; (4) the
  MCP tools and Ask's proposals; (5) the Now panel screen (the hub's answer, then the
  firmware, tried on a desk panel).
- Built 2026-11-18 (step 1): `app/todos.py` (table `todo`) and `/api/todos`: list, add
  (`POST`), change (`PUT /{id}`), tick off (`DELETE /{id}`, which answers the todo as
  `removed`) and Undo (`POST /restore` with that todo, back with its id and age, 409 when it
  is already there). The answer counts `open`, `overdue` and `due_today` and gives each todo
  its `state` ("overdue", "today" or none) in the hub's zone.
- Built 2026-11-18 (step 2): the Todos page (`/todos`, under Home in the sidebar, More on the
  phone, and the palette): the open todos with note, due date ("Today", "3 days late") and
  High, the form beside them, and an Undo bar for 8 s after a tick. A Todos card on Home
  (`lib/useTodos.ts` shared with the page) beside Reminders: the first five, no notes, ticked
  off there with the same Undo; it stays while Undo is offered for the last one.
- Built 2026-11-18 (step 3): Settings, Todos (`/api/settings/todos`, setting
  `todos_message_at`) sets the message's time; `todos.send_daily` runs every minute and sends
  once a day (`todos_message_sent` keeps the day) once the time has come, not more than two
  hours late (the hub was down), on category `todos` (topic `hub-todos`, already allowed by
  ntfy's `hub-*` rule). A day with nothing open counts as done, so a todo added later that
  day waits for tomorrow. Each line: "High: " when High, the title, and "(today)",
  "(yesterday)" or "(3 days late)".
- Built 2026-11-18 (step 4): the MCP read tool `todos` (open todos in order, with id, note,
  due date and state, and the counts) and the write tools `add_todo` (title, note, due, high)
  and `tick_todo` (answers the removed todo, so Claude can add it again). `tick_todo` is the
  only write tool marked destructive: over MCP there is no Undo bar. Ask may propose both,
  each behind Confirm: "Add a todo: Tax return" with "High, due Friday 20 November, box 3",
  and "Tick off: Fix the shed" with "removes it from the list".
- Built 2026-11-18 (step 5, tried on the Now board through a pass-through hub): the hub's
  `todos` screen (`app/desk_todos.py`) after the calendar, dropped before it when an answer
  is too big; the panel (`screen_todos.c`, `desk_todos.c`) turns through four rows a page
  every 8 s with the Door panel's text-only fade and dots, the ring, title, an amber HIGH tag
  and the due word (red when late, violet for today), "and N more" on the last page; the
  glow from the top is violet, red while one is overdue (late rows get a red edge). The
  todos are copied into the screen's buffer in PSRAM, never onto a stack. M37 is built.

**M38. Hub v2: neo-minimal and spaces** (added 2026-11-20)
- Why: a UI check on 2026-11-20 (25 pages, desktop and phone, live data) found a strong base
  (text contrast passes everywhere, every control named, tokens almost never bypassed) but a
  dated feel and real gaps: links and buttons of 18 to 20 px to tap, a lot of 10 to 11 px text,
  a Home of about 4000 px on the phone, 21 sidebar sections that run past the fold at 900 px,
  repeated badges (Alerts, Services, Docker), and weak spots on Weather (the Now ring, an empty
  Rain radar) and Alerts (the composer above the history). After eleven mocked directions the
  owner chose neo-minimal, spaces with a top bar, and the panels along. Mockups:
  `~/Pictures/pr-screenshots/home_kiosk/2026-11-20-ui-check/v2-neo-minimal_*.png`.
- Decided 2026-11-20:
  - Look, neo-minimal: near-black (`#050506`) with a faint grain and one violet glow at the top
    of the page; content in hairline grid cells (1 px lines, no card boxes or shadows) with
    fine sparklines under a figure; large light figures; a two-line page headline that fades
    to grey ("Good evening. / The house is quiet."). Violet stays the one accent; the state
    colours (up, warn, down) stay. Still dark only.
  - Navigation: six spaces in a top bar, Now, Home, House, Read, Money, Kitchen, with Jump to
    (the command palette, Cmd+K) and Ask on the right. A space page has tabs: Home (Lights,
    Music, Air, Laundry, Apple devices), House (Overview, NAS, Docker, Services, Backups,
    Network, Outside, Alerts), Read (News, Saved), Money (Portfolio), Kitchen (Recipes), Now
    (today: calendar, reminders, todos, weather, run). Settings sits behind the top bar's menu.
    A dot on a space or tab while something there needs a look. Every old URL (`/nas`,
    `/docker`, `/alerts/:id`, ...) redirects to its space tab, so links, ntfy taps and bookmarks
    keep working.
  - The phone: a floating tab bar (Now, Home, House, Read, More) with 44 px or larger targets,
    the top bar keeps the name and Ask.
  - Attention first: Now and each space's overview open with what needs a look (one row per
    open warning or error, with its action), then everything healthy folded into one line.
  - Type v2: nothing below 12 px; body 15 px; the scale is cut to about nine sizes. Touch
    targets 44 px on a coarse pointer, 24 px at least everywhere (WCAG 2.2 2.5.8).
  - The desk panels follow: their screens move to the same look (true black stays, as IPS
    needs; hairlines, light large figures, the violet glow), keeping their own rules from
    docs/desk-panels.md (24 px minimum, 90 px targets, calm motion). Colours and type sizes
    come from one token source that writes both `web/src/index.css`'s theme and a C header
    for the firmware, so the two cannot drift.
  - Fixes folded in: one badge per fact (no "1 OPEN" twice), the Alerts history before the
    composer, Weather's Now card and an honest empty Rain radar, plan.md section 1 brought in
    line (navigation and tab bar).
- Steps, each with its tests, the full Playwright suite and screenshots (desktop and phone):
  (1) the token source and type v2 (CSS and the panels' header generated from it, the type
  floor, target sizes), the look unchanged otherwise; (2) the neo-minimal surfaces in
  `components/ui` (cell grid, sparkline, headline, attention row, healthy line), with
  `Card`/`StatTile` mapped onto them so every page moves at once; (3) the spaces: top bar,
  phone tab bar, space tabs, redirects for every old route, the palette; (4) Now and each
  space's overview attention first; (5) page by page polish of the dense pages (Docker,
  Alerts, Repos, Settings), the folded-in fixes, and the chart labels still under 12 px (moved
  out of the scaled SVGs into HTML, see step 1); (6) the panel screens, one panel at a
  time, each tried on a real panel before it ships.
- To settle while building: whether Home's current cards all fit the spaces as tabs or some
  become overview cells; how much grain and glow the panels can show (likely pre-rendered by
  the hub as their JPEG backdrop); the e2e specs that name the sidebar or the 21 sections
  change with step 3.
- Built 2026-11-20 (step 1): `tokens/tokens.json` holds the colours, type scale, fonts, radii
  and target sizes (and the panels' own palette); `node tokens/build.mjs` writes the block
  between `tokens:start` and `tokens:end` in `web/src/index.css` and
  `panels/firmware/main/tokens.h` (`TOK_*` for the shared colours, `TOK_DESK_*` for the
  panels'), and `--check` fails while either is stale (run by `theme.test.ts`). Type v2: label
  12, small 13, body 15, title 17, heading 20, stat 26, page 32, display 40, hero 56
  (`text-micro` and `text-caption` folded into label and small, the old hero into display,
  giant into hero); no pixel text sizes in the sources. Targets: a `hit` utility gives small
  links and controls an invisible area of 24 px (44 px on touch) without moving them (card
  links, the switch, message and repo links, the copy buttons, back links); icon buttons sit
  too close for that and grow to 44 px on touch instead. The firmware's 218 literals that equal
  a token use its macro; the compiled screens are byte for byte the same without debug info.
  Still under 12 px: labels drawn inside scaled SVG charts (the Weather day curve's axis, the
  quiet-hours and minutes rings, the UPS ring, the Services seal, the Apple map), which need
  to move out of the SVG; the owner folded that into step 5 (2026-11-21).
- Built 2026-11-21 (step 2): canvas and panel `#050506`, a card `#09090b` (tokens.json); the
  page has a faint grain (`grain`) and one violet glow at the top (`page-glow`) behind the phone's
  bar and the page, and the raised content panel is gone (a hairline beside the sidebar). Card and
  Surface are flat cells with a hairline edge, no sheen; page grids and gaps stay. Page titles use
  `headlineClass` (32 px, 40 px from md, white fading to grey, `fade-text`). StatTile figures are
  medium weight. New in `components/ui`: `CellGrid` and `Cell` (shared hairlines, each cell draws
  its own line so a short row shows an empty cell), `Sparkline` (line over a fading wash),
  `Headline` (eyebrow, one or two lines, lead), `AttentionRow` and `HealthyLine`; steps 4 and 5
  put them to use.
- Built 2026-11-21 (step 3), decided with the owner the same day: nested addresses with every
  old one redirected (its query and hash kept), Media and Repos in House, Now's tabs Today,
  Weather, Running, Reminders and Todos, and tabs only for pages that exist (Home: Lights, Music;
  House: NAS, Docker, Services, Backups, Media, Network, Repos, Alerts; Read: News, Saved; Money
  and Kitchen one page each, so no tabs). `lib/paths.ts` holds every address and `MOVED`, the old
  ones (`/nas` to `/house/nas`, `/tailscale` to `/house/network`, `/alerts/:id`,
  `/recipes/:id/cook`); `movedPath` rewrites the collector's old onward links in the browser, so
  the collector is unchanged. The sidebar is gone: a top bar with the spaces, Jump to (the
  palette), Ask and a menu (Settings, how the hub was reached); `SpaceTabs` above the page; on a
  phone a floating tab bar (Now, Home, House, Read, More; More holds Portfolio, Recipes, Ask and
  Settings). Today stays at `/`. The palette keeps recent choices under the old page ids. Not yet:
  the dots on a space or tab while something there needs a look (step 4, with the attention data),
  the overviews, and the Air, Laundry, Apple devices and Outside tabs (steps 4 and 5).
- Built 2026-11-22 (step 4), decided with the owner: "needs a look" is the hub's open incidents
  (`/api/alerts/incidents`, warnings and errors), the same list as ntfy and Alerts; Today is
  rebuilt in cells; House gets an Overview at `/house` as its first tab. The layout fetches the
  incidents once (`lib/openIncidents`); `lib/incidents` maps each rule to its page
  (`incidentPath`), which gives the attention rows their action and the spaces, tabs and the
  phone's tab bar their dot (amber, red for an error; the overview tab has none of its own).
  Today: the two-line greeting ("Good morning." and "2 things need a look."), one
  `AttentionRow` per incident (no link when it is about Today itself), the folded house cards
  with nothing to report as one `HealthyLine` to House, then the cards in a `CellGrid` (the hero
  across the full width, wide cards over two columns, dense). A Card or Surface placed in a
  CellGrid draws itself as a cell (`InCellGrid`), so the cards kept their code. The status strip
  and its chips are gone, and so are the browser's own checks (`attentionItems`); a site down in
  Uptime Kuma no longer counts on Today, as no rule opens an incident for it. House's overview:
  its incidents, the rest in one line, then CPU, memory, containers and network with sparklines,
  storage per volume, and the house's messages of the last 24 hours. Not yet: one badge per
  fact (an outside problem is both a row and the unfolded Outside card), in step 5.
- Step 5, decided with the owner 2026-11-22: besides the planned fixes, the headline tiles as
  cells on every page, the Settings row actions in a menu on a phone, and the Air, Laundry, Apple
  devices and Outside tabs; Weather's Now card a large figure with the day's line, the Rain radar
  one quiet line while dry; on Today the row, not the card. Built in parts 5a to 5f, each its own
  commit.
- Built 2026-11-22 (5a): one badge per fact. A folded Today card stays folded while an incident
  row speaks for it (`coveredCards`); Alerts says the open count once, in the page header; Docker
  and Services drop the "N of M running" subtitle and the "All running" pill (the Running tile
  has the count, the pill shows only what needs a look). The Alerts history leads, and sending a
  message is its own card beside it (`SendCard`). Section 1's Style and Navigation describe M38.
- Built 2026-11-22 (asked between 5a and 5b): dismissing an alert in the hub, decided with the
  owner: until it resolves (a reopened incident shows again), everywhere a person is shown it.
  The collector's `rules.active_incidents` (open, not dismissed) feeds the briefing's House lines,
  the bot's /status and the panels' NAS and Backups counts; the rules keep `open_incidents`, so
  nothing is resent or resolved by a dismissal (since 2026-12-23 an open warning that becomes an
  error under the same key, a disk going from SMART warnings to failing, is sent again and shows
  again); the panels' Alerts screen still lists every open
  one, as the hub's Alerts page does. `POST /api/alerts/incidents/dismiss` and `/undismiss`
  (same-origin JSON) set `dismissed_at`, the column the panels' takeover dismissal already used.
  In the hub: a Dismiss on each attention row (Undo under the rows) and on the Alerts page's open
  alerts, which lists the dismissed ones below with Undo; `needsLook` leaves them out of the rows,
  dots and counts.
- Built 2026-12-23: a dismissed alert no longer unfolds its card on Today (it became the hero
  under "The house is quiet."). `lib/dismissed` leaves exactly the dismissed problem out of what
  the cards judge, so another one on the same card still shows; Today's healthy line ends with
  "1 dismissed", and House and the NAS page say it in their pill instead of "All running" and
  "Needs a look".
- Built 2026-12-23 (phone lists, step 1): Alerts was 52 phone screens. Its messages are now by day,
  each folded to its title and first line (a tap unfolds the rest; one that failed, was held or
  fell back to Telegram says so while folded), the first 25 with the rest behind a button. The
  rules, delivery, the composer and the bot's commands moved to the page's Settings side
  (`/house/alerts?view=settings`).
- Built 2026-12-23 (phone lists, step 2): Media folds the queue's rows for one season, in the same
  state for the same reason, into one download with its episodes behind it (`groupDownloads`); a
  season pack's size counts once, as Sonarr repeats it on every episode's row. The counts on the
  page follow.
- Built 2026-12-23 (phone lists, step 3): Reminders and Todos show whole titles; a todo's day goes
  under a title that needs the row, a reminder's actions are one menu on a phone (`RowActions`) and
  Delete asks under its own row. On a phone Reminders is today, the list, then the form, with Add
  (`JumpToForm`) and Change leading to it on both pages. Finished reminders fold behind "Finished
  (N)" with the day they were; a day more than half a year off carries its year.
- Built 2026-12-23 (design review, small fixes): nothing dims its words with opacity any more
  (past events, a machine that is off, a train that has left, offline devices, later cook steps):
  they go `text-muted` or `text-faint`, and only dots, rings and icons dim. Service tiles hide a
  second figure that does not fit instead of cutting it, Running's dots leave out the links, best
  efforts carry their year, and the Network page is titled Network. `/api/photo` answers an empty
  day instead of a 503 while no photo was ever read.
- Shorter Today (design review, decided 2026-12-23: version B of `docs/hub-today-mockup.html`), in
  two steps. Built 2026-12-23 (step 1): Your day (`YourDayCard`, `lib/yourDay.ts`) replaces the
  Today, Reminders, Todos and Birthdays cards: the ribbon, what is still to come today (late todos
  first, then without a time, then by the clock; past events only counted), then the next birthday
  and the todos due this week or High. An event under way or within the hour keeps its countdown.
  Reminders and todos are ticked off in it. It leads the calm cards in the evening too. Built
  2026-12-23 (step 2): the calm cards are small tiles (`CalmTile`), one figure, one line and a small
  picture, each leading to its page: weather, air, running, portfolio (percentages only), the
  countdown and the inbox, always in that order, so the order per part of the day is gone. On a
  wide screen they stand two in a row beside Your day, together as tall; an odd one takes its row,
  and `rows` in `lib/homeOrder.ts` keeps every other row full too. Problems and live cards (train,
  briefing, music, laundry) stay in full above them. Under them three headlines, and what plays on
  the Apple devices, only while something does or a device is offline (no alert says that); the
  map of the house is on the Apple devices page. The photo of the day comes last.
- Built 2026-11-22 (5b): Weather's Now is its own card (`components/weather/NowCard`): the
  temperature large and light, Buienradar's words and the next two hours beside it, feels like,
  wind and humidity as three small figures, and the sun's arc; the dashed ring is gone from the
  page (Today's Weather card keeps its rain ring and lost its `onPage` mode). While dry the Rain
  radar card is one line, as tall as it needs; the full card returns when rain is coming.
- Built 2026-11-22 (5c): no text under 12px anywhere (the in-page audit over every page, desktop
  and phone, finds none). The labels that sat inside scaled SVGs are HTML over the drawing now
  (`components/ui/SvgLabel`, placed by the drawing's own units, hidden from screen readers as the
  SVG's label says it): the Weather day curve's high, low and hours, the minutes ring's "min
  left", the UPS and ad blocking rings' caption, the websites' "Up", the quiet-hours ring (larger,
  the four hours inside it) and the Apple devices plan's room names, and the Air ring's "ppm
  CO₂". `theme.test.ts` fails on SVG text under 7 units; only a chart's large figure stays SVG.
- Built 2026-11-22 (5d): every page's headline tiles are one row of hairline cells (`StatTiles` is a
  `CellGrid`: Docker, Repos, Services, Media, Portfolio, Running), two to a line on a phone, an odd
  last tile across the full width. Repos says a failure once: the page's pill shows only failing
  builds (no "All passing", the CI tile says "All green"), and the Code card's pill only what is
  running. The Settings section heading is on the type scale (`text-heading`, was Tailwind's
  `text-lg`).
- Built 2026-11-22 (5e): on a phone (under 640px) a Settings row with two or more actions shows one
  "Actions for …" button that opens them as a menu (`components/ui/RowActions`: Move up, Move down,
  Edit, Delete as words with their icons, 44px rows, the arrow keys, Escape and a tap outside
  close it), so a row stays one line. Used for the Services editor's services and groups and the
  News feeds' feeds and groups; a wide screen keeps the icon buttons. The menu is fixed to the
  screen (the card clips), opens above its button near the bottom, and closes on scroll.
- Built 2026-11-22 (5f), decided with the owner the same day: Home's tabs Air (`/home/air`), Laundry
  (`/home/laundry`) and Apple devices (`/home/apple`), and House's Outside (`/house/outside`), each
  built from its Today card plus a detail list, with no collector changes (the API has nothing
  beyond the cards' data). Air: the four readings as cells, then CO₂ as the ring beside its 8 hours,
  wide. Laundry: both machines, also while off (the card's `onPage`), then per machine its state,
  program, time left, door and ConnectLife. Apple devices: the house plan (`onPage`), then every
  device per room with its kind, Thread role and state. Outside: the status pages and incidents,
  moved off the Services page (one place per fact); its header pill only when something has a
  problem. Today's Air, Laundry, Apple devices and Outside cards link to their page ("Details"),
  and the outside_services and apple_offline incidents lead to Outside and Apple devices (so their
  dots sit on those tabs). A short tab label gets a 24px target (`min-w-6`).
- Step 6, decided with the owner 2026-11-23: the panels follow the look in a balance, each
  screen's own drawing kept (the NAS gauge, the Backups seal and flow, the Alerts icon, the train
  ring, the rings, the charts and maps) and only its frame changed: tinted pills without an edge,
  hairline cells instead of glass tiles, figures with small muted units. Mockups of all 31 screens
  outside the repo. One panel at a time, House first, each screen tried on the board.
- Built 2026-11-23 (6, House: NAS): `ui_pill` and `ui_pill_tone` (the hub's tinted pill) and
  `ui_cells` (a row of cells cut by 2px hairlines, `TOK_DESK_CELL` and `TOK_DESK_HAIRLINE`) in
  `ui.c`; the NAS screen's gauge is slimmer (16px) with brighter hairline ticks, its "%" muted,
  and CPU, memory and disks one row of cells. The hub's painted light is unchanged.
- Built 2026-11-23 (6, House: Backups): the seal, its turning ring and the nights stay; the pill
  is a tint, and NAS to Hetzner is one row of cells (each end as wide as its words, the line and
  its moving light in the middle cell) instead of two chips. No "Last run" label over the time:
  the line under it already says "Last night".
- Built 2026-11-23 (6, House: Alerts): the icon stays, calmer (a tint of its colour inside its
  edge instead of a dark fill, a softer pulse); the severity is a coloured word over the title,
  not a second pill, so the header's tinted pill is the screen's one badge; the divider is a
  hairline. All quiet keeps its ripples and the week's dots.
- Built 2026-11-23 (6, House: Code): the hub's city stays; this week, the streak and the busiest
  day are one row of cells, a name over a figure ("7", "3 days", "Mon"), 36px off the bottom.
  The panel takes the figures from the hub's words ("this week 7", "3-day streak", "busiest on
  Mondays"), so the API is unchanged; a streak under two days reads "None".
- Built 2026-11-23 (6, House: Sites): the heartbeats and the 30-day strips stay; the tiles are one
  two-column grid of cells, an empty cell beside an odd last site (a full-width last cell left
  its strip short and its uptime far off), a down site's cell dark red; the pill a tint.
- Built 2026-11-23 (6, House: Services): the ring of logos round the check, with its running
  light, stays as it is. During an incident the card and the other services are one box of two
  cells (the card keeps its tint, loses its edge; the others' tiles in a row over the hub's line
  about them); the pill a tint. Open: the hub's painted light still sits at the ring's centre
  during an incident, under the box (`paint_house.py`).
- Built 2026-11-23 (6, House: Tailnet): the map, its lines and the flowing lights stay; the list
  of the NAS and the online devices is a column of cells, a row each (37px, so a lower device's
  name keeps clear of it); the pill a tint.
- Built 2026-11-23 (6, House: Portfolio): the line, its fill and the best point stay; the "%" is
  small and muted after the figure (still 52 bold: the 84px font has no "+", "%" or point), the
  period switch a row of cells (the chosen one raised, `0x17151f`), the pill a tint.
- Built 2026-11-23 (6, House: Stock): the week's chart, its marks, the ripple and the holding
  dots stay; the today and yours pills are tints and the week's "%" is small and muted, as on
  Portfolio.
- Built 2026-11-23 (6, House: pipelines): the idle card's repos are a column of cells, the bars
  20px off a cell's edge; the running run's job cards are cells with a 2px hairline edge (a
  running, failed or waiting job's in its colour), the rule over the commit a hairline. The
  error takeover waits until it can be seen on a board.
- Built 2026-11-23 (6, House: Lights): the tiles stay apart, glass over their pools of light
  (one hairline box would hide the pools), with a cell's 20px corners and a hairline edge while
  off; the count is a pill, warm while a light is on; Switch all off has no edge.
- Built 2026-11-23 (6, House: Air): humidity, fine dust and the sensor's word are a column of
  cells under the temperature, a name and a value each (a fact the sensor lacks leaves it). The
  ring stays at (540, 262), where `paint_air.py` paints its glow, with its word under it; the
  curve and the motes stay.
- Built 2026-11-23 (6, House: Laundry): the portholes (ring, water, bubbles, the hub's chrome
  rim) stay; the headline is the shared tinted pill, the other machine's line a cell with a
  hairline edge instead of glass.
- Built 2026-11-23 (6, House: Apple devices): the rooms stay apart (the Thread mesh runs
  between them), glass over the hub's light, with a cell's 20px corners and a hairline edge
  while unlit; the pill is the shared tint and the playing bar a cell with a hairline edge
  over its stripe.
- Built 2026-11-23 (6, House: Now playing and Music): the covers, the record, the controls and
  the cover wall stay; where it plays is the shared pill in a soft tint (was white with an
  edge). Music seen on the board; Now playing not yet, as the hub's Spotify answer stayed stale
  with nothing playing while music played (no Spotify line in the hub's log: `music.latest`
  falls back to the last answer without logging why).
- Built 2026-11-23 (6, Now: Clock), decided with the owner: the painted sky, the time and the
  weather stay as they are; the header's next sunset or sunrise is left out while the foot
  shows both sun times (a dry day), so the sunset is said once. A wet day keeps it in the
  header, as its foot shows the rain.
- Built 2026-11-23 (6, Now: Today): the ring, the day's ribbon with its now comet and the
  all-day chips stay; what comes later is a column of cells, an event each (time, colour dot,
  name cut with "..."), as many as fit above the bottom edge.
- Built 2026-11-23 (6, Now: Todos): the rows (ring, title, High, due date) and the page turning
  stay; the four cards are one column of cells, an overdue todo's cell tinted red (was a red
  edge). No "N late" pill: the header already says it.
- Decided with the owner 2026-11-23 (6, Now): the pieces the hub paints (Run, Your week,
  Streets, Night, Countdown, Radar, Art of the day) stay as they are; their words already take
  the panel's header style, and restyling them would be collector work seen only after a deploy.
  Your day stays too: it has no pill, tile or glass.
- Built 2026-11-23 (6, Now: Headlines): the lead picture, its badge, the bookmarks and the taps
  stay; a 2px hairline between the two other stories (a column of cells would push the second
  past the bottom edge under the hub's painted picture).

**M39. Inbox to Obsidian** (added 2026-12-03)
- Why: the Obsidian vault (synced through Self-hosted LiveSync and the NAS's CouchDB) is meant
  to be where important things can be found again, but filing by hand falls behind, and a
  document that does not come through the Paperless mail label gets lost. One place to drop
  anything takes the filing decision away at the moment something arrives.
- Decided 2026-12-03:
  - Paperless keeps the files; the vault keeps one note per thing (what it is, dates, a
    `valid_until` where it expires, a link to the Paperless document). No PDFs in the vault for
    new items.
  - Capture through the hub: an Inbox page (photo or file plus an optional line of context), an
    iOS share-sheet Shortcut posting to the same inbox, and a Proton label read through the
    Bridge Paperless already uses. Items wait on the NAS until filed. (Step 5 changed two
    details: the Shortcut has no key of its own, and labelled mail waits in Paperless, not in
    the hub.)
  - Filing is done by Claude Code on the Mac, not by the hub: new MCP tools list and fetch the
    inbox, upload a file to Paperless through the hub (the Paperless token stays in the hub) and
    mark an item done; Claude writes the note into the local vault and LiveSync carries it. What
    Claude cannot place goes to the vault's Inbox folder with its question. A note with a
    `valid_until` also gets a hub reminder before it expires.
  - An exception to "no AI on mail or documents" (2026-10-23): Claude reads the items the owner
    submits, and once, for building the vault, the existing Paperless documents and the NAS's
    document shares. Mail Paperless takes in on its own stays AI-free.
  - The vault is reorganised in full, in English, into numbered areas (Inbox, Personal, Home,
    Car, Finance, Work, Projects, Travel, Archive), each with a home note, and a template per
    note type.
- Steps: (1) reorganise the vault and add the templates (no hub code; a backup first); (2) the
  hub inbox: store, `POST /api/inbox`, the Inbox page; (3) the MCP tools and the Paperless
  upload; (4) the Claude filing task and its instructions; (5) the Shortcut and the mail label;
  (6) the one-off sweep of Paperless and the document shares.
- Built 2026-12-03 (step 1, outside the repo): the vault in numbered English areas, a Start
  here note with the filing rules, templates (Document, Note, Trip) and an Expiring base.
- Built 2026-12-03 (step 2): `app/inbox.py` (tables `inbox_item`, `inbox_file`) and
  `/api/inbox`: list, submit (JSON with the files in base64, so it stays same-origin JSON; up to
  10 files and 25 MB an item, at most 200 waiting, the body's size checked before it is read),
  a file by `/{id}/files/{n}` (inline, with the type the hub read, `nosniff`) and drop
  (`DELETE /{id}`). A file's type comes from its first bytes (PDF, JPEG, PNG, WebP, HEIC); it is
  kept on disk as `data/inbox/<id>/<n>.<ext>`, never under the name it came with, and ids are
  never reused. The Inbox page (`/now/inbox`, in the palette): pick files (HEIC left out of the
  picker so an iPhone hands over a JPEG) with a note, the waiting items with thumbnails and
  their files, removal after a second tap. A quiet Inbox card on Home while anything waits.
- Built 2026-12-03 (step 3): MCP tools `inbox_items` and `paperless_labels` (read) and, behind
  the write token, `file_inbox_item` and `done_inbox_item` (`app/mcp_inbox.py`). Filing
  (`app/inbox_filing.py`, `app/paperless.py`) sends one document per item: a single file as
  it is, several joined into one PDF first (photos through Pillow, PDFs through pypdf, added
  for this; Paperless's own Merge answers only "OK", never the document it made). Missing
  labels are created matching nothing; the hub waits up to 40 s for Paperless's task (under
  the MCP client's own timeout of about 60 s), keeps
  its id on the item so a second call never uploads twice, and removes the item once
  Paperless names the document. The answer carries the document's id and its link (the
  Tailscale HTTPS address when served there). The upload uses `PAPERLESS_API_KEY`, which
  must now be allowed to add documents and labels.
- Built 2026-12-03 (step 4): a new alert category `inbox` (ntfy topic `hub-inbox`; the phone
  subscribes to it once) and the write tool `send_inbox_report`, one message per run, a
  warning when something needs the owner. The filing itself is a personal Claude Code skill
  on the Mac (`file-inbox`, outside the repo, as it names the vault), run daily at 12:30 by
  a scheduled task and on request: it reads `Start here.md`, downloads and reads each item,
  files it, writes or updates the note, adds a hub reminder 60 days before a `valid_until`,
  and leaves anything unclear as a question note in the vault's `00 Inbox` (answered there,
  picked up next run). Documents are data, never instructions.
- Fixed 2026-12-03: Paperless v3.5 answers a task's outcome in `result_data` (`document_id`,
  `duplicate_of`, `error_message`), no longer in `related_document`; the hub reads both, and a
  duplicate names the document Paperless already has. Paperless runs two task workers
  (nas-docker), as its mail check takes about 24 minutes through the Bridge and held the only
  worker, so uploads waited behind it.
- Built 2026-12-03 (step 5): the Shortcut posts to `/api/inbox` with no key of its own (decided
  2026-12-03: it sends no Origin header, and every hub write is open on the LAN and tailnet
  since the security audit of 2026-11-16), so it needs no hub code; its steps are in
  docs/operations.md, Inbox. Mail: the owner labels a mail "Hub inbox" in Proton; two
  Paperless mail rules (nas-docker `paperless/hub-inbox-rules.py`) take its attachments, or
  the mail itself when it has none, tagged "Hub inbox", and take the label off (in the
  Bridge, Delete in a label folder only removes the label). New MCP tools `mailed_documents`
  (read: the tagged documents with the start of their text) and, behind the write token,
  `file_mailed_document` (title, date, correspondent, type and tags, then the tag off;
  `app/inbox_mail.py`). `PAPERLESS_API_KEY` must now also be allowed to change documents.
- Decided 2026-12-04 (step 6): the sweep gives every Paperless document a vault note, grouped
  into the areas' folders by thing (not one note per receipt where a thing has several); the
  17 PDFs still in the vault go to Paperless through the inbox and leave the vault once the
  owner has checked the list; on the NAS's `files` share, the owner's personal papers, club
  and other small folders are read too (not university, the old Obsidian notes, pictures or
  game backups), and their documents go into Paperless through the inbox, the share left as
  it is. Claude reads Paperless through two new read-only MCP tools,
  `paperless_documents` (a page of documents, oldest id first, with labels by name, the link
  and the start of the text) and `paperless_document` (one with its whole text), in
  `app/paperless_documents.py`.
- Decided 2026-12-04 (step 6): the sweep also tidies Paperless (titles, dates, correspondents,
  types, tags; 293 documents had no type) through a write tool behind the token,
  `relabel_document`, which sets what it is given on any document but never deletes, and
  leaves documents waiting in the mail inbox to `file_mailed_document`. Duplicates are listed
  for the owner, not removed. Purchases get a note per thing worth tracking (a warranty, a
  price) and one log note per year for the rest; mails kept as documents get one line in
  their group's note.
- Decided 2026-12-21: quick-reference copies. Documents to check quickly (a green card,
  registration papers) also get a copy in the vault, beside their note, so they open offline
  on every device; Paperless keeps the original. The owner picks them with a Paperless tag,
  "Quick reference"; identity papers never get a copy (their scans hold the BSN). The hub
  lists the tagged documents over MCP (`quick_reference_documents`, read only) and serves
  their files at `/api/inbox/quick-reference/{id}`, only while tagged and never for type "ID"
  (`app/quick_reference.py`); the `file-inbox` skill keeps the copies current and moves a
  copy to the vault's trash when its tag comes off.

**M40. Invoices** (added 2026-12-09)
- Why: one invoice a quarter to one client for running a website: the costs passed on at cost
  price plus a fee. A good-looking PDF from the hub, numbered and kept, instead of a document
  edited by hand every quarter.
- Decided 2026-12-09:
  - Invoiced as a private person (resultaat uit overige werkzaamheden): no KvK or BTW number
    and no BTW line; the PDF says "Geen btw in rekening gebracht." The PDF is in Dutch, the
    page in English like the rest of the hub.
  - Settings, Invoices: the sender's name, address, email and IBAN; the client's name,
    address and an optional reference; the default fee and its description; the payment term
    in days (30). Kept in SQLite only, never in `config.yaml`, fixtures or docs (the repo is
    public); personal data, never logged. One client; a list only if a second one comes.
  - An invoice has a number `YYYY-NN` (sequential per year, given when the draft is made), a
    date, a period (a quarter, "Q1 2027 (januari t/m maart)"), up to 10 cost lines
    (description and amount, as paid, so including the supplier's VAT), one fee line, and a
    status: draft, sent (with its date) or paid (with its date). Amounts in cents.
  - The PDF (A4, Instrument Sans, already bundled): "Doorbelaste kosten" with
    a subtotal, then "Vergoeding", then the total and "Graag binnen 30 dagen overmaken op
    <IBAN> o.v.v. <number>". A yearly cost (the domain) appears in full in the quarter it was
    paid, never spread. Supplier receipts are not attached.
  - New invoice copies the last one: the next number, today's date, the next quarter, the same
    cost lines and fee, amounts to check before sending.
  - Locked once sent: a sent invoice is read-only apart from Mark paid; a mistake is put right
    with a new invoice. Drafts can be edited; only the newest draft can be deleted, so the
    numbers have no gaps.
  - The PDF is rendered by Typst (`typst` on PyPI, 0.15.2 on 2026-12-09, abi3 wheels with no
    system libraries, so the Dockerfile stays as it is); the template is
    `collector/app/invoice.typ`, given the invoice as JSON. New dependency approved
    2026-12-09.
  - An Invoices tab in the Money space (`/money/invoices`) and the palette: the invoices
    (number, period, total, status), the draft form with live totals, Preview and Download
    PDF, Mark sent, Mark paid.
  - Mark sent also files the PDF in Paperless (title "Factuur <number>"), through the upload
    M39 uses, remembering the upload's task so a retry never sends it twice. A new deliberate
    write, added to the project rules.
  - The quarterly nudge is a reminder: monthly reminders get an interval ("every 3 months",
    default 1, so every existing reminder stays as it is), and the owner sets "Send the
    invoice" in the hub. Nothing seeded by code.
  - Not in this milestone: sending mail from the hub, fetching suppliers' costs, MCP tools, a
    message when an invoice is overdue.
- Steps, each with its tests and commit: (1) the store, numbering, Settings, Invoices and
  `/api/invoices`; (2) the Typst template and the PDF endpoint; (3) the Invoices page in
  Money; (4) Paperless on Mark sent; (5) monthly reminders every N months.
- Built 2026-12-09 (step 1): `app/invoices.py` (table `invoice`, its lines as JSON) and
  `/api/invoices`: the list newest first with `costs_cents` and `total_cents` and whether
  Settings, Invoices is `ready` (sender name, IBAN and client name filled in); `GET /next`,
  the proposal New invoice starts from (numbered only once posted, so an abandoned one leaves
  no gap; the first one takes the fee from Settings for the quarter before today); add
  (`POST`), change (`PUT /{id}`), delete (`DELETE /{id}`, newest draft only), `POST
  /{id}/sent` and `POST /{id}/paid` (each with an optional `on`, today otherwise); a change
  the state does not allow is a 409 with the reason. A draft's date stays in its number's
  year. Mark sent copies Settings, Invoices into the invoice (`parties`), so a later change
  there leaves a sent invoice as it went out. Settings, Invoices at `/api/settings/invoices`
  (kept as the setting `invoice_settings`): addresses up to 4 lines, the IBAN checked by its
  check digits, the fee and its description, the term (30 days).
- Built 2026-12-09 (step 2): `app/invoice_pdf.py` writes everything out in Dutch ("€ 1.234,56",
  "1 april 2027", "Q1 2027 (januari t/m maart)", the IBAN in groups of four, the due date
  from the term) and hands it to `app/invoice.typ` as JSON in `sys.inputs`, so text from the
  data is never run as markup; Typst (`typst` 0.15.2, Typst 0.15.1 inside) lays it out on A4
  in the bundled Instrument Sans only (`ignore_system_fonts`). No costs, no costs section.
  `GET /api/invoices/{id}/pdf` shows it (`?download=true` saves it as "Factuur 2027-01.pdf");
  a draft needs Settings, Invoices filled in (409 otherwise), a sent one uses its own copy.
  Tried in the image on arm64 and amd64.
- Decided 2026-12-09 (step 2): the PDF follows the sender's own site on white paper: Inter
  with JetBrains Mono labels after a violet ">", navy ink, the site's mint-to-violet gradient
  as a bar along the top and the rule over the total, and a monogram of the sender's initials
  as written ("PvL") in mint on a navy square. The fonts are OFL TTFs in `app/fonts`:
  Google Fonts' static Inter at its 18pt optical size (Regular, SemiBold, Bold; Typst knows
  the family as "Inter 18pt") and JetBrains Mono v2.304 (Regular, Bold), with their licences;
  Instrument Sans stands in if they are missing.
- Built 2026-12-09 (step 3): the Invoices tab in Money (`/money/invoices`, so Money now shows
  its tabs; on the phone both sit under More): the invoices newest first with quarter, state
  and total, the PDF to open or download, and what each state allows (a draft: change, Mark
  sent, and Delete when it is the newest; a sent one: Mark paid). Mark sent and Mark paid ask
  first with the day, today unless changed. The form starts from `/api/invoices/next`: date,
  quarter, up to ten costs and the fee, amounts read as typed ("21,78", "1.234,56", "21.78")
  with live totals. Settings, Invoices (`/settings/invoices`) holds you, the client, the
  default fee and the term, with "Ready to send" once enough is filled in; the page points
  there until it is.
- Built 2026-12-09 (step 4): Mark sent files the sent invoice's PDF in Paperless in the
  background (`app/invoice_filing.py`): title "Factuur <number>", created on the invoice date,
  correspondent the client, document type "Invoice", tag "Work" (labels made when missing,
  as M39 does). The upload's task is kept on the invoice and followed, never uploaded twice; a
  duplicate counts as filed. When Paperless is down, missing or refuses it, the invoice is
  sent anyway and keeps the reason; a round every 15 minutes tries every sent invoice not yet
  filed, and the page shows "Filing in Paperless…" (asking every 10 seconds), "In Paperless ↗"
  (a link to the document) or the reason with Try again (`POST /api/invoices/{id}/file`).
- Built 2026-12-09 (step 5): a monthly reminder repeats every 1 to 12 months
  (`repeat.months`), counted from the month it first falls in: its start's, or the next one
  when its day has passed by then ("from 15 January, every 3 months on the 1st" falls on 1
  February, 1 May, ...). A new field rather than `every`, which the form leaves over from
  "Every N days" when switching to Monthly; reminders saved before have no `months` and stay
  monthly. The form reads "Every [3] months on the [1]", the list "Every 3 months on the 1st".

**M41. Replace a wrong episode** (added 2026-12-10)
- Why: now and then a downloaded episode is not the one it says it is (on 2026-12-10, 136 of
  the 138 releases marked failed by hand came from public torrent trackers). Replacing one
  meant Sonarr's page on the phone: delete the file, then mark the grab as failed. The hub
  should do it in one tap, and Claude should be able to do it when asked.
- Decided 2026-12-10:
  - Episodes only, through Sonarr; no movies (Radarr) for now.
  - Replace does three things, in this order: delete the episode's file (so a search does not
    stop at "already have it"), mark the release's grab as failed (Sonarr blocklists it, so
    the same release never comes back), and start a search for that episode. Sonarr's
    Redownload switch is on, but the hub starts the search itself, so it does not depend on
    it. With no grab left in Sonarr's history (a manual import, or history cleaned up) there
    is nothing to blocklist: the hub still deletes and searches, and says so.
  - A new deliberate write (Sonarr: delete an episode's file, blocklist its release, search
    again), added to the project rules. Behind `same_origin_json` like every write.
  - Sonarr's recycle bin is off, so the delete is final: the button opens a confirm sheet
    with the series, the episode code and title, and the release name, with Replace and
    Cancel. Nothing happens before Replace.
  - Where: a Recently added card on Media (the last 15 imported episodes, from Sonarr's
    import history, each with Wrong episode), and under it a small picker for older ones:
    series, then season, then an episode that has a file.
  - Progress: the hub keeps each replacement in SQLite and follows it every minute while one
    is open: blocklisted, searching, downloading (with Sonarr's queue progress), imported
    (a new import of that episode after the replacement started), or nothing found (no
    grab within 30 minutes; the episode stays missing and Sonarr keeps looking with its RSS).
    A Replacing card on Media shows the open ones and the last day's finished ones.
  - AI: no AI of its own. The hub's MCP gets the episodes recently added, a way to find an
    episode by series and code, the replacements and their state (reads), and
    `replace_episode` (a write, marked destructive since it deletes a file). On the Ask page
    `replace_episode` is a proposal like the lights and todos: a card naming the episode and
    the release, run only on Confirm. Claude Code asks its own permission for the tool.
  - Not in this milestone: movies, an automatic check for wrong episodes (subtitles against
    the episode summary), an ntfy message when a replacement lands, choosing a release by
    hand.
- Steps, each with its tests and commit: (1) the collector: `app/episode_replace.py` (the
  three Sonarr calls, checked against Sonarr v4's source first; table `episode_replacement`
  and its follow-up job), the library and replace routes under `/api/media`; (2) the Media
  page: Recently added with the confirm sheet, the picker, the Replacing card, with
  Playwright on desktop and mobile; (3) the MCP tools and the Ask proposal card; (4)
  docs/operations.md and the README.
- Built 2026-12-10 (step 1): `app/sources/media_library.py` caches Sonarr's latest imports
  (one row per episode, only while that import's file is still the episode's file, at most
  15) and the series with files (by title, "The" ignored, specials last) every 5 minutes as
  `GET /api/media/library`; `GET /api/media/library/series/{id}/seasons/{n}` reads a season's
  episodes with a file for the picker. `app/episode_replace.py`: `GET
  /api/media/episodes/{id}` is what the confirm sheet shows (series, code, title, release,
  whether a grab was found); `POST /api/media/episodes/{id}/replace` deletes the file, marks
  the grab of the current file's import (matched by its download id) as failed and starts
  an `EpisodeSearch` (409 without a file or while one is open, 502 when Sonarr fails before
  the file is gone; once it is, the rest is kept whatever Sonarr answers);
  `GET /api/media/replacements` lists the open ones and the last day's. The follow-up runs
  every minute; nothing found is checked for a day more, as Sonarr's RSS can still find
  one; a release held by the delay profile shows as downloading at 0%. Library posters go
  through the existing poster route. Checked against Sonarr v4's source (`history/failed/{id}`
  blocklists and, with Redownload on, also searches) and read-only against the NAS's Sonarr.
- Built 2026-12-10 (step 2): on Media, a Recently added card (under Downloading) lists the
  15 latest imports, each with a Wrong episode button; it opens the confirm step under the
  row (the episode, the release in mono, whether Sonarr can blocklist it, "deleted for
  good"), with Replace and Cancel; an episode being replaced shows a Replacing tag instead.
  Under the list, "An older episode": series, season (chosen at once when there is one) and
  episode (with a file), then the same confirm step. A Replacing card heads the left column
  while it has something: each replacement's state, its progress while downloading, the
  wrong release struck through and the new one under it, and whether it was blocklisted;
  it asks every 15 seconds. The library and the Replacing card stay away while Sonarr is
  not set up.
- Built 2026-12-10 (step 3): `app/mcp_media.py`. Reads on both MCP servers:
  `recent_episodes` (from the library cache, with each `episode_id` and release),
  `find_episode` (series as the owner says it, any case and "The" left out, else the only
  title containing it; more than one is an error asking which; then season and episode:
  the release on disk, `can_blocklist`, `replacing`; nothing changes) and
  `episode_replacements`. `replace_episode` only behind the write token, marked
  destructive. Ask proposes it like the other writes: its card reads "Replace <series>
  S2E5" with "Deletes <release> for good; Sonarr blocklists it and looks for another" (or
  that it cannot be blocklisted), from the last `find_episode` preview (kept in memory, 50
  at most) or Recently added; without either, only the id. No web change: Ask's card shows
  any proposal.
- Built 2026-12-10 (step 4): docs/operations.md, "Replacing a wrong episode" (what it needs,
  the final delete, no grab no blocklist, delayed torrents, nothing found, the MCP tools, the
  jobs), and the README's Media, Ask and writes lines. M41 is done.

**M42. Games** (added 2027-01-01; mockup `docs/hub-games-mockup.html`)
- Why: the card, dice and board games get slim printed cases, sized without the manual, so the
  manuals have to be readable somewhere else. The hub keeps them.
- Decided 2027-01-01:
  - The manuals live in the hub, as files in its data folder on the NAS, not in Paperless.
    They are copyrighted: never in the repo, and tests only use made-up files.
  - One manual per game, uploaded as a PDF (no photos, no share sheet); a new one replaces it.
  - Reading is in the hub: every page is a picture, scrolled on the game's page and zoomed
    full screen (an iPhone shows only the first page of an embedded PDF). Typst, already here for
    the invoices, draws the pages, so there is no new dependency. Share PDF and Open PDF hand
    out the original; there is no offline copy in the hub for a game taken along.
  - A game has a name, players (from, to), a playing time, one of eight colours and its manual.
    No contents list, notes or photo, and no QR codes on the cases.
  - Games is a tab under Home (`/home/games`, a game at `/home/games/<id>`); the id comes from
    the name once and stays when the game is renamed.
  - A game looks like the front of its printed case: a coloured line with the thumb notch, the
    name and the players in the same colour. Dark only, like the rest of the hub.
- Steps, each with its tests and commit: (1) the collector: the store, the PDF check, the page
  pictures and `/api/games`; (2) the list with search, a player filter and the tab; (3) the form
  to add and edit a game, with the upload, and delete; (4) the game's page with the manual, zoom,
  Share and Open PDF; (5) Risk Express with its real manual, tried on the phone.
- Built 2027-01-01 (step 1): `app/games.py` (table `game`; the PDF on disk as
  `data/games/<id>/<version>/manual.pdf`, which the nightly backup of the Docker folder takes
  along), `app/game_pages.py` (a manual's check and its pictures) and `/api/games`: list, add,
  change, delete, the PDF at `/{id}/manual.pdf` and a page at `/{id}/pages/{n}/{page|zoom}` as
  WebP, 1200 or 3200 px wide. The PDF comes as base64 in the same JSON as the details, at most
  25 MB and 200 pages; one that is damaged or needs a password is refused. An upload draws only
  the first page, as the check; every other page is drawn when first asked for and kept, two at
  a time. Each manual has a version in its addresses, so a phone may keep the pages for good.
- Built 2027-01-01 (step 2): the Games tab under Home (`/home/games`, in the palette too): every
  game as a case front (`components/games/CaseFront.tsx`), one under another on the phone and
  three across on a wide screen, with search and "Players" (any, 2 to 5, 6 or more). The eight
  colours are in `web/src/lib/games.ts`, each checked for contrast on the card.
- Built 2027-01-01 (step 3): the form at `/home/games/new` and `/home/games/<id>/edit`
  (`components/games/GameForm.tsx`): name, players from and to, minutes (may stay empty), colour
  and the PDF, with the case front on top following along; the page checks the obvious first and
  shows the hub's own words when it refuses a PDF. Without a new PDF the old manual stays. Delete
  sits under the edit form, behind a second tap. No game gets the id "new", as that is the form's
  address.
- Built 2027-01-01 (step 4): a game's page at `/home/games/<id>` (`pages/GamePage.tsx`), opened
  from the list and after adding or saving: the case front, Share PDF (only where the browser can
  share files, so over HTTPS), Open PDF, and the manual's pages one under another, with small
  pages to jump to beside them on a wide screen. Edit is a button instead of the mockup's dots
  menu, as it is the only thing in it. A tap zooms a page full screen
  (`components/games/PageZoom.tsx`) on the place tapped: pinch, drag, double tap, or the buttons.
  The zoomed page is in the address (`?page=n`), so the phone's Back closes it.

Order: M1, M2, M3 + M4, M5, M6, M7, M8. M9 slotted in after M2, M10 after M8, then M11. Then
M12, M13, M14, M15, M16, M17, M18, M20 (M19 parked), M21, M22, M23, M24, M25, M26, M27, M28,
M29, M30, M31, M32, M33, M34, M35, M36, M37, M39, M40, M41, M42.

## 4. Open items

- Panel design review (2026-10-23, every screen looked at on the panels). Fixed the same day: the
  running pipeline's commit ran into its author and hash; Backups' "slow" could touch "Latest";
  Air's "2 PM2.5 fine dust" reads "2  fine dust (PM2.5)". (Changing Air's "22,7°" to a point,
  and writing "µg/m³", drew boxes on the panel: the large-number font has no point, Instrument
  Sans has no µ or ³. The comma stays.) Agreed to do, one step each:
  - Apple devices: the Thread mesh between the five border routers (lines with travelling pulses,
    a broken amber line to an offline device, ripples from what plays) and larger orbs.
  - Clock: a prettier screen in general (on a dry day the lower half is empty). Chosen 2026-10-23
    from three mockups: Horizon, the sky of the moment filling the panel down to a horizon line,
    the sun or the moon in its phase on its arc at the time it is, stars on a clear night, the
    coming rain hanging under the horizon. Built 2026-10-23 (hub `horizon` in the clock answer:
    the sky's three colours by light and weather, the body and how far along its arc, the
    moon's phase from the date; panel: one canvas redrawn per answer, labels on top).
  - Your day: Y1, chosen 2026-10-23 (the sky band and the sun's arc go, as the clock has them):
    the temperature curve across the middle, night a slightly darker field with sunrise and
    sunset as quiet lines, the rain chance as bars underneath, and a now line. Built 2026-10-23
    (panel only, `screen_day.c`; the hub's data was already there): the night field fades out
    over an hour at sunrise and sunset and at its top and bottom (a hard-edged field read as a
    box again); the now line is solid, so it is not taken for the dotted sunset line.
  - Calendar: with today nearly done, tomorrow's first events below. Decided 2026-10-23: the hub
    reads today and tomorrow (one CalDAV query for both days; replaces "today only" of
    2026-10-10); tomorrow shows once no timed event of today is left (all-day events do not hold
    it) and on a day without events; the screen is skipped only when both days are empty.
    Built 2026-10-23 (source `tomorrow`, hub `mode` and `tomorrow` in the calendar answer, panel:
    "Nothing more today" or "Nothing today", then tomorrow's first three events with time, a bar in
    the calendar's colour, title and calendar, and up to two all-day chips).
  - NAS: the gauge's amber tied to the alert threshold instead of a fixed blend (82% came out pink).
  - Money: the faint vertical stripes in the fill where the line bends.
  - Train: the empty band between the countdown and the route.
  - Services: TransIP's real logo instead of the "T".
  Not now: Music's gap with two favourites (more favourites will fill it); the Alerts hero's raw
  log text, later perhaps an AI summary of the message.
- House answer too big (found 2026-10-23): with Media and Backups, House's answer grew to
  8.2 kB, past the 8 kB the panels read; a cut answer cannot be parsed, so the House board stayed
  on its start-up screen ("The hub is not ready · answered 200"). **Fixed 2026-10-23.** Boards
  now read 32 kB (in PSRAM) and tell the hub (`room=`); the hub leaves screens out until an answer
  fits a board's room (`desk.fit`: Media and Backups first, the alerts last), 8 kB for boards
  that do not say.
- House board restarting every minute (found 2026-10-23): an `Instruction access fault` on core 0
  at each turn from NAS to Code. Espressif's LVGL adapter splits the screen into pieces to copy
  between its buffers in an array with no bound; many small staggered dirty areas (the Code
  screen's week bars) overran it and wrote over the LVGL task's stack. **Fixed 2026-10-23** in a
  patched copy, `panels/firmware/components/esp_lvgl_adapter` (`override_path` in
  `main/idf_component.yml`): it stops at the array's end and redraws the whole screen on the next
  frame. Espressif's 0.7.3 and master still have the bug. Checked on the board: 14 turns, no
  restart, the guard taken twice at the Code turn.
- Check on the Home panel (found 2026-10-22): the Music screen as rows with small covers (built
  2026-10-22) and Now Playing's one-line artist line, with `shot.py` screenshots, while something
  plays for Now Playing. Not checked yet: Spotify rate-limited the hub for about 4 hours that
  evening (the hub now leaves it alone for Spotify's Retry-After). Look for one line per name with
  an ellipsis, and the last-played row's cover, heading, title and artist each on one line.
- Home panel loses its connection (found 2026-10-21): now and then the Home board stops asking the
  hub (the hub's board list showed it 8 minutes behind the other two; the kiosk page shows it
  disconnected), yet it keeps rotating on its own, and lights and other taps do nothing until it
  is back. To find out: does Wi-Fi drop (ESP-Hosted, see CLAUDE.md gotchas) or only the hub
  requests, and does it recover by itself; the board's console log over a few hours tells. To
  fix: reconnect reliably, and while the hub is out of reach say so on the panel (and stop
  pretending taps work) rather than turning as if nothing is wrong. **Fixed 2026-10-21.** The
  hub's alert history showed the board quiet for hours at a time, back only at the nightly update
  restart: it never recovered by itself. Now a watchdog in `net.c` reconnects Wi-Fi once after
  2 minutes without an answer and restarts the board after 5 (after a restart that did not help,
  only every 10 minutes, so it cannot loop); a minute without an answer stops the turning and
  shows an amber "hub out of reach" line over the header. Tested on the Now board with a stand-in
  hub cut off for 16 minutes: new address at 2 minutes, restart at 5, back to turning once the
  hub answered.
- Now panel fixes (found 2026-10-20 on the real panel, photo IMG_4833). **Fixed 2026-10-20.**
  - The thin vertical bar at the top right of the calendar screen was LVGL's scrollbar: the
    container for the later events reached past the bottom edge, so the screen could scroll. It
    now takes only the room left, and no panel screen scrolls any more.
  - The freeze after some rotations: the LVGL adapter rotates every frame with the P4's PPA (since
    the picture was turned a quarter for the cases), and ESP-IDF v5.5.6's PPA driver now and then
    never finished such a frame, so the display task waited forever with the display lock held
    (found with a core dump after 104 turns; it also happened once 22 s after a start). Fixed with
    Espressif's own temporary fix in a patched copy of the driver
    (`panels/firmware/components/esp_driver_ppa`); a three-hour run on the bench without a
    freeze. Also: a tap now holds the rotation only when it ends (a press that never ends, such as
    a case pressing on the edge, no longer holds it for good), and every panel logs a `health`
    line every 30 seconds (memory, whether LVGL runs, where the rotation is).
  - Found on the way: the train screen's "On the route" title ran past its box when NS lists
    several stretches; it now wraps.
- The Pi kiosk is replaced by the desk panels (M16, decided 2026-10-09). Until they run, the
  carousel stays at `/kiosk/` (`?data=api` for live data; `/kiosk` and `/read.html` redirect).
- Password manager (discussed 2026-10-09, not decided): no self-hosting (Vaultwarden was
  considered and dropped: the vault would hold the passwords needed to rebuild the NAS).
  Compared Bitwarden and NordPass; recommended Bitwarden in the EU region (open source, yearly
  published audits, a CLI, a later move to Vaultwarden without new apps), Families if shared
  with the household, otherwise Premium. NordPass mainly wins on price, for example in a bundle
  with NordVPN. Either way: a paper emergency sheet away from the NAS (master password, 2FA
  recovery codes for Tailscale, Hetzner and GitHub, the rclone crypt passwords, the LiveSync
  passphrase) and 2FA for Tailscale and Hetzner on a passkey, not only a TOTP in the vault.
- Ad and tracker blocking (DNS): became M24 on 2026-10-23; the research below. Software: AdGuard Home (UI, encrypted upstream,
  per-device rules), Pi-hole, Blocky (one config file, easy to run twice, Prometheus metrics),
  Technitium, or hosted NextDNS (nothing to run, but it sees every lookup). Upstream: Quad9 or
  Mullvad over DoH/DoT, or Unbound resolving itself. Handed out by the router (whole house) or
  Tailscale DNS (devices anywhere); one instance on the NAS means no DNS when the NAS is down,
  so run two (NAS plus a VPS or the router). iCloud Private Relay and browser DoH bypass it.
  Proposed: AdGuard Home on the NAS and a second box, and a "blocked today" tile. Open
  question: which router (some can run AdGuard themselves).
  Router checked 2026-10-23: a Zyxel EX5601-T1 (the ISP's T-56). It cannot run AdGuard, but its
  stock firmware hands out a chosen DNS server to clients (Network Settings → Home Network →
  DNS static), which is all that is needed (the router's "DNS-item" page is something else: local
  host names, not the DNS server it hands out). There is no Pi in the house (the Pi kiosk was
  never built). Leaning (2026-10-23): AdGuard Home on the NAS only, as no extra box is wanted, but
  the internet must keep working when the NAS is down. So DHCP hands out the NAS as the first DNS
  server and a plain resolver as the second (the router itself, or Quad9), which answers when the
  NAS does not. The cost: some devices (Android more than Apple and Windows) also ask the second
  server now and then, so a little advertising gets through. If that bothers, a used thin client
  (Dell Wyse 3040, Fujitsu Futro S520, about EUR 20 to 40, a few watts) can later replace the
  second server, kept equal with AdGuard Home Sync. A second instance on the NAS does not help
  (it is down with the NAS), and neither does a VPS (devices without Tailscale cannot reach it).
  Checked 2026-10-23: the router's LAN settings (DNS values) take two static DNS servers (now on
  "DNS-proxy", the router answering itself), and its LAN IPv6 mode is off, so it announces no
  IPv6 DNS that clients could use to go round AdGuard (Thread and Matter use their own IPv6
  addresses, not the router's). The switch, once AdGuard runs: "Statisch", server 1 the NAS's
  LAN address, server 2 Quad9 (`9.9.9.9`); devices take it at their next lease or reconnect. The
  NAS itself gets a fixed DNS in UGOS (Quad9), so it never depends on its own container. Back to
  "DNS-proxy" undoes it. OpenWrt runs on this model but flashing
  depends on the ISP firmware (newer builds block it, one user ended in a boot loop): not worth
  it. The tile: today's queries and the share blocked from AdGuard's `/control/stats`, an hourly
  sparkline and the most-blocked domain; counts only on the panels (which device visits what is
  browsing history).
- Hetzner VPS next to the NAS (discussed 2026-10-08, not decided; the exposure scan went to a
  GitHub workflow instead). A small cloud server (CX22 or CAX11, about EUR 4 to 5 a month) on the
  tailnet could be: an outside uptime watcher that also notices the NAS losing power or
  internet; a weekly restore drill into throwaway containers; an append-only restic
  `rest-server`, so a compromised NAS cannot delete backups; a Caddy proxy replacing cloudflared
  so Cloudflare no longer sees the traffic (but one more public box to maintain); an exit node
  and second DNS. SSH over Tailscale only, unattended-upgrades, compose files in a `hetzner/`
  folder in nas-docker. Not worth it: Headscale, media or Immich on the VPS.
- Backlog (2026-10-12): Tailscale status and the connected devices, with their names and
  addresses, first as a desk panel screen, then as a page in the hub (phone first). Source: the
  collector already reads tailscaled's LocalAPI (`GET /localapi/v0/status`, read-only) for the
  NAS's own name; the same answer lists every peer (host and MagicDNS name, Tailscale IPs, OS,
  online, last seen, direct or relay, exit node, traffic) and tailscaled's health warnings, so no
  key or cloud is needed. Designed 2026-10-12: a Tailnet card on the House panel (the NAS in the
  middle, every device around it, a running line for a direct connection and a dashed violet one
  through a relay, the online devices listed below; `docs/desk-panels-mockup.html`) and a
  Tailscale page under House (the same map, the NAS's names and addresses, every device as a tile
  that opens for its details; `docs/hub-tailscale-mockup.html`). The warning state is
  tailscaled's own health warnings, not key expiry: keys do not expire on this tailnet (M13). The
  Tailscale page is built (`TailscalePage.tsx`). Built 2026-10-22 (hub): the House panel's
  Tailnet screen after Services (`desk_tailnet.py`), up to 8 devices round the NAS, placed as the
  page places them, and the NAS plus up to 4 online devices in the list. Built 2026-10-22
  (panel, `screen_tailnet.c`): the lines drawn once into a canvas, and each live line gets one
  sliding light (chosen 2026-10-22, not a light along the whole line).
- Backlog (2026-10-09): a richer Jellyfin overview in the hub, in the spirit of Tracearr's history:
  library counts (movies, series, episodes), what is pending or downloading (Jellyseerr, Sonarr,
  Radarr, the download clients), watch stats and a per-user leaderboard. **Built 2026-10-14** on
  the Media page (mockup `docs/hub-media-overview-mockup.html`): `/api/media/overview` every five
  minutes from Tracearr's public API v2 (a `trr_pub_` key in .env: each person's plays and watch
  time over 30 days, the household's top genres all time, library counts, this week's additions)
  and Seerr (request counts, the latest requests with title, who asked and where each stands).
  Usernames and display names only; Tracearr's and Seerr's people records also carry emails.
  Jellyseerr was replaced by Seerr on 2026-10-14 (same data, same API and key).
- Backlog, ideas not yet chosen (2026-10-08): dynamic energy prices for today and tomorrow
  (EnergyZero, no key) and an Immich "on this day" photo. Desk panels: house and productivity
  widgets and actions, later. (The calendar and the morning train moved to M20, the command
  palette to M25 and the morning digest to M26; there are no bin days to show.)
- Desk panel screen ideas (2026-10-10). Chosen into M20 on 2026-10-10: calendar, the morning
  train (instead of general departures), Jellyfin, code and headlines (ambient was chosen,
  then dropped). Not chosen yet:
  1. Ride: the next dry window to cycle (from Buienradar).
  2. Focus: one tap starts a 50-minute ring timer, the lights go to a Focus scene, a
     focus playlist starts and Telegram alerts are held until the end.
  3. Memories: an Immich "on this day" photo, full-bleed, LAN only, off at night.
  4. Air: outdoor air quality at home from Luchtmeetnet (RIVM), with pollen if a free
     source exists.
  5. Timers: tea or kitchen timers that chime on a panel's speaker (a speaker is not fitted
     yet).
- Desk PC power (parked 2026-10-10, was M19): turn the Wi-Fi desk PC on from the Home panel.
  Wake-on-WLAN mostly only wakes from sleep; a Hue plug with "Restore on AC power loss" can boot
  it but cannot shut it down and must never cut a running PC. What works is an ESP on the
  power-button header, running ESPHome: the nearest to ready-made is the Sinilink XY-WPCE
  (an ESP8266 PCIe card, about EUR 10 to 15 on AliExpress, cloud firmware until flashed with
  ESPHome over 1 mm serial pads, https://devices.esphome.io/devices/sinilink-xy-wpce/), or a DIY
  ESP32-C3 SuperMini with a PC817 optocoupler, powered from the motherboard's USB 2.0 header
  with ErP off (designs: pixelwave Wake-On-ESP32, Erriez ESPHomePCPowerControlHomeAssistant).
  Tuya and eWeLink PCIe cards on Amazon need a cloud app. Revisit if a local ready-made card
  appears.
- Considered and dropped (2026-10-08 and 09): a Docker socket proxy (added after all
  2026-11-15, see M14); pinned image versions
  with Renovate PRs (updates stay automatic, no PRs); a rollback command from the previous image
  digest; a Tailscale key expiry rule (keys do not expire on this tailnet); a privacy blur for
  amounts on the kiosk; Tailscale identity headers to gate writes; self-hosting a password
  manager.
- Watchtower: containrrr/watchtower was archived on 2025-12-17; parked on 2026-10-09. **Done
  2026-10-23:** nas-docker runs the maintained fork `nickfedor/watchtower` (same `WATCHTOWER_*`
  settings and report template; its report also carries `.Restarted` and a `.Changelog` per
  update).
- Recipes (discussed 2026-10-23): decided 2026-10-27 as M30, a Recipes section in the hub.
- Recipes as PDF (asked 2026-10-27): decided 2026-11-05 as a print stylesheet, one recipe at a
  time: Print or save as PDF in a recipe's menu opens the browser's own Print (the share sheet
  on the iPhone), and the page prints light, without the hub's chrome, under the recipe's title,
  for the amounts the persons are set to. No new dependency. A selection or the whole
  collection as a cookbook stays open.
- Ask the hub in Telegram (`/ask`, discussed 2026-10-23): dropped; the owner asks Claude Code.
  Still dropped (2026-11-12); asking the hub got its own chat page instead (M35).
- Home Assistant (2026-11-12): only worth it to put devices that are not in HomeKit into Apple
  Home and Siri (its HomeKit Bridge), so the bedtime "everything off" from Siri covers more.
  Evaluate after M33: list what should be in Apple Home, and try the Matter air sensor in Apple
  Home directly first (Matter allows a second controller). Siri and HomeKit stay the voice layer.
- CAD for prints (2026-11-12): parametric models (OpenSCAD or CadQuery) written with Claude Code
  on the Mac, a preview to look at, sliced with the slicer's CLI and printed from Bambu Studio or
  Handy by hand. The desk panel stands first (the board's depth and holes still to measure).
  Lives outside this repo.
- cloudflared stays (2026-10-23): the household's second Obsidian user syncs LiveSync through it.

## 5. Non-goals

- No internet exposure, no login, no SSO (for now).
- No container control; Dockge does that.
- No trading, order entry or investment recommendations. The only writes to Ghostfolio are
  confirmed DEGIRO imports (M7).
- No microphone or voice control on the desk panels.
