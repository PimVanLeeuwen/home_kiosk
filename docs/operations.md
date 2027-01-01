# Operating notes

My notes for running this on my own NAS, desk and accounts: the paths, names and steps are
specific to that setup. The overview is in the [README](../README.md).

## Configuration

- **Secrets** go in `.env` next to the compose file on the NAS; `.env.example` lists every key
  and where to find it. Nothing secret goes in `config.yaml` or the repo.
- **`collector/config.yaml`** is an example of the rest (hosts, places, devices, feeds and
  services to seed, alert chats, portfolio indices and report schedule). Your own copy goes in
  `collector/config.local.yaml`, which git ignores and the collector reads instead when it
  exists. On the NAS it is `/volume1/docker/home_kiosk/config.yaml`, mounted into the
  container by `docker-compose.yml`: put it there before deploying, or the collector runs on the
  example (it logs which file it read). Feeds, services and alert settings are edited in the
  app afterwards; the file only seeds an empty database.
- **The photo of the day** (House panel, plan.md M27) reads Immich with the same
  `IMMICH_API_KEY` as Immich's service tile: the key must be allowed to read memories, assets
  and people (an admin key, or one with those permissions). Immich is reached on the
  `widgets.host` at port 2283; set `photo.immich_url` in the config only if it lives elsewhere.
- **Runs** (plan.md M28) come from Apple Health through Health Auto Export (Premium, for its
  REST automation). Put a long random `RUNS_KEY` in `.env` (`openssl rand -hex 24`) and the
  `running:` block from `config.yaml` in the NAS's config. In the app, add an automation: type
  REST API, URL `https://<nas>.<tailnet>.ts.net/api/runs/health` (the hub over Tailscale), header
  `Authorization` with `Bearer <RUNS_KEY>`, data type Workouts, format JSON, export version 2,
  Include Route Data and Include Workout Metrics on, date range Since Last Sync, Batch Requests on.
  Only runs are kept; a run sent again replaces itself. iOS decides when the automation runs and
  Health is locked with the phone, so a run can take some minutes to hours to arrive; opening the
  app sends it at once.
- **Runs from COROS** (M28) need no key or config: open Settings, Running on the hub's ts.net
  address, choose Connect COROS and sign in with the COROS account; COROS sends you back to
  `/api/coros/callback` on that address. The hub registers itself with COROS (again only when
  the address changes), keeps its sign-in in SQLite and renews it by itself; from then on it looks for new runs every 15 minutes ("Look for new runs"
  looks now). Health Auto Export keeps sending the Apple Watch's runs: a run that arrives both
  ways (COROS also writes to Health, or both watches were worn) is kept once, the COROS copy.
  COROS allows 50 FIT files a day; the hub only downloads a day's files when that day's list
  changed. "COROS asks to sign in again" in Settings means the sign-in was withdrawn or ran
  out: connect again.
  Every 3 hours the hub also reads COROS's daily figures (resting heart rate, VO2max,
  threshold pace, race predictions); Settings shows what it read. A line "coros: ... answer
  not read; its shape: ..." in the collector log (digits masked) means COROS answered in a
  form the reader does not know yet.
- **Runna's plan** (M28) comes from its Calendar Sync: in Runna, Profile, Connected Apps &
  Devices, Connect Calendar, copy the feed's address into `RUNNA_ICS_URL` in `.env` (a
  `webcal://` address is fine) and keep `running.runna_feed` in the NAS's config. The hub reads
  it hourly; the address is a secret and never shows in the logs or the hub's answers.
- **Your streets** (M28): the streets under the runs are fetched per area, from Settings,
  Running. The runs are grouped by place (within about 15 km); home is the area with the most
  runs. Each "Fetch the streets" sends one request to OpenStreetMap's public Overpass service
  for a box round that area's runs (it tells Overpass that area; nothing else is sent). Your
  streets (the Now panel and the Running page) show home's runs only and count the rest as
  "elsewhere"; the last run (the Now panel and the Running page) gets its own area's streets
  once fetched. Fetch again after running
  somewhere new. Until then the routes are drawn on their own.
- Senders on the NAS post to `http://<nas>:8000/api/notify` with the `X-Notify-Key` header
  (`NOTIFY_KEY`); see the nas-docker README, *Alerts*. A sender on another machine adds a
  `host` field (the Proxmox VM's Watchtower sends `"host": "proxmox"`): its report then reads
  "Watchtower on proxmox" and goes out without update notes, which read the NAS's own Docker.
- **ntfy** (plan.md M31): the hub sends every message to the NAS's own ntfy (the stack in
  nas-docker, README *ntfy*), one topic per category (`hub-backup`, `hub-rules`,
  `hub-reminders`, `hub-todos`, `hub-inbox`, ...), as soon as `NTFY_TOKEN` is in `.env` and the `ntfy:` block from
  `config.yaml` is in the NAS's config.
  Telegram then only gets a message when ntfy fails, and the Alerts page says why. Errors arrive
  Time Sensitive; in quiet hours the rest arrives silently instead of being held, and the morning
  briefing still sums up the night. Replies in Telegram (the bot, the explainers) stay there.
  Alerts, Settings has the switch to go back to Telegram only. A tap on a notification opens the
  message's own page in the hub (`/alerts/<id>`, for 7 days, which leads on to `/house/alerts/<id>`): put `hub.url` (the hub's Tailscale
  address) in the NAS's config for that. ntfy's users and tokens (`hub`, `phone`, `kuma`), the
  iPhone's setup and Uptime Kuma's direct line are in the nas-docker README, *ntfy*; a new or
  restored phone needs the ntfy app, the server and the `phone` login again, and Tailscale on
  to show the text. Disk and storage alerts, big portfolio moves, the Portfolio report and the
  morning briefing come with a picture (`app/paint_notify.py`), kept with the message for its
  page.

## Deploying

A push to `main` runs lint, tests, the web build and e2e, then builds and pushes both images
(`pimvanleeuwen/home-kiosk-collector` and `pimvanleeuwen/home-kiosk-dashboard`, `:latest` and
`:<sha>`). Watchtower on the NAS pulls `:latest` nightly, so anything merged to `main` goes live.
The compose file is copied into `nas-docker/home_kiosk/`; change it here first.

The collector never gets Docker's own socket. The `docker-proxy` service (wollomatic's
socket-proxy) hands it a filtered copy in a shared volume, read by `nas.docker_socket`
(`/var/run/docker-proxy/docker.sock`), that allows only GET on the container list, one
container's details, logs and stats, and events; anything else is refused and logged as "blocked
request" in the proxy's log. A new Docker call in the hub needs its path added to the proxy's
`-allowGET` in the compose file. The collector also runs with no Linux capabilities and a
read-only image: as root without capabilities it can still read and write files root owns, but
not files of another user that are not open to all. UGREEN gives `data/` and rclone's `config/`
to your user and the `admin` group (10) only, so the collector joins that group (`group_add`);
keep anything else it mounts root-owned, in group 10, or world-readable.

Moving an existing NAS to this setup (once): copy the new compose file, set
`nas.docker_socket: /var/run/docker-proxy/docker.sock` in the NAS's
`/volume1/docker/home_kiosk/config.yaml`, then `docker compose up -d` in the stack. Check that
`docker logs docker-proxy` shows no "blocked request" lines after an hour, and that the NAS
page still lists the containers.

The collector answers only to names it knows, against DNS rebinding (`app/security.py`): any IP
address, `localhost`, `host.docker.internal` (Watchtower and rclone's `backup.sh` post there),
the name in `hub.url`, and the NAS's Tailscale name, full and short, as the `hosts` job reads it.
Anything else gets 421 "Unknown host name." and a warning in the collector's log ("refused a
request for the unknown host name"). Opening the hub by another name (a `.local` name, an AdGuard
rewrite) needs that name in `hub.host_names`.

## Backups of the hub itself

Every night at 02:00 the collector also mirrors all repos of PimVanLeeuwen and
Hubble-Community-Cafe (no forks) as bare git repos into `/volume3/backups/github`, so the 03:00
rclone run takes them to Hetzner. It is an exact copy: a repo deleted on GitHub goes from the mirror
too. Owners are picked with `mirror: true` in `collector/config.yaml`; a failed run goes to Telegram.
To restore one: `git clone /volume3/backups/github/<owner>/<repo>.git`, or push it back to a new
GitHub repo with `git push --mirror <url>` from inside the mirror.

At 02:45 the collector writes a consistent copy of its own database (`VACUUM INTO`) to
`data/backup/collector.db`, which the 03:00 run takes along. To restore: stop the collector, put
that file in place of `data/collector.db`, and start it again.

## Recipes: the one-time Tandoor import

Done on 2026-10-27; Tandoor is gone since (its last dump and export:
`/volume3/backups/tandoor-final`). The importer (`app/recipes/tandoor.py`) was removed on
2026-11-16; it is in git history should that export ever need importing again.

## Install on a phone or laptop

The hub is an installable app (a web app manifest and a service worker): it opens full screen
from the home screen, and without the hub it still shows the last data it saw, marked as stale.
Browsers only allow this over HTTPS, so install it from the Tailscale address
(`https://<nas>.<tailnet>.ts.net`), not from `http://<nas LAN IP>:8083`; the LAN address keeps
working as a normal website. On an iPhone: open the Tailscale address in Safari, Share, Add to
Home Screen. A home screen icon made before (a plain bookmark) has to be removed and added again
to become the app. The Pi kiosk at `/kiosk/` is not part of the app.

## Home Screen widgets (Claude app)

Widgets made in the Claude app on the phone read five small JSON answers from the hub, at
`https://<nas>.<tailnet>.ts.net/api/widget/<name>` (`collector/app/phone_widgets.py`):

| Name | For |
|------|-----|
| `running` | next session, the week against the plan, the last run with its splits, form, the year's run days and bests |
| `headlines` | the hub's headlines (one per group, at most 20), each with its topic, article link and picture |
| `portfolio` | today, month, year and all-time change, 30 days as %, holdings by weight with today's change, the top 3 movers |
| `spotlight` | the House panel's stock of the moment: share price over a year, today's and the year's change |
| `sleep` | last night from COROS (score, time asleep and in bed, stage shares, bedtime and wake time, HRV, the stages with their minutes for a sleep chart), the last 14 nights and the week's average |

They are GET only, need no key and answer from what the hub already holds, so they are fast and
never wait on an outside service. There are no secrets to set: the Ghostfolio token and the rest
stay in the NAS's `.env` as before. Every answer has `updatedAt` (Unix ms) and `stale`; before
the hub has data, or if building an answer fails, it is still a 200, marked stale and empty. The
portfolio and spotlight hold percentages and the share price only, never amounts; runs carry no
route. Sleep is read from COROS every half hour after waking until last night's score is in
(`sources/coros_sleep.py`), kept on the NAS, and also served at `/api/sleep` for the hub. Each item's `url` (and the top-level `url`) opens the article or the hub's own page.

Reachable only inside the tailnet, through tailscale serve; nothing is exposed beyond it. In the
iPhone's Tailscale app, turn on VPN On Demand so the phone stays connected when widgets refresh
in the background. Try it from any device on the tailnet:

```bash
curl -s https://<nas>.<tailnet>.ts.net/api/widget/running | python3 -m json.tool
```

To make a widget, ask Claude in the phone app for a Home Screen widget and give it the URL; it
asks to approve the hub's address as a website. The Claude app pauses widget updates when it has
not been opened for 7 days.

## Ask

The Ask page (plan.md M35) answers with Claude, so it needs the Anthropic key in `.env` and its
switch on in Settings, AI. It shares the monthly cap (`ai.cap_eur`, EUR 10 by default; a
`cap_eur` in the NAS's config wins). The conversation lives in the browser only; the hub keeps
the token usage, never the text.

An Apple Shortcut can ask too ("Ask Hub", under Apple Shortcuts below). A change it proposes
comes back in `proposals` and is never made: open the Ask page for that.

## Apple Shortcuts

Shortcuts reach the hub on `https://<nas>.<tailnet>.ts.net`, so the phone needs Tailscale on.
They need no key (see The share sheet under Inbox, which has the two inbox shortcuts). Each one
sends its *Dictionary* with *Get Contents of URL*: method POST, header
`Content-Type: application/json`, request body File set to the dictionary. It then puts the
answer in a *Text* and checks that for a word only a good answer has; otherwise it shows the
answer in an alert.

- **Hub Todo**, in the share sheet for URLs, Safari web pages and text, or run on its own:
  1. *Ask for Input*, Text, "What needs doing?" (at most 120 characters).
  2. *Dictionary* with `title` = Provided Input and `note` = Shortcut Input (at most 500
     characters; empty is fine).
  3. *Choose from Menu*: Today, Tomorrow, No date. For the first two, *Format Date* (Custom,
     `yyyy-MM-dd`) of the current date, after *Adjust Date* by 1 day for Tomorrow, and *Set
     Dictionary Value* `due`. No date leaves `due` out: the hub refuses an empty one.
  4. Post it to `/api/todos`; a good answer contains `"todos"`.
- **Ask Hub**, also by voice ("Hey Siri, Ask Hub"):
  1. *Ask for Input*, Text, "What do you want to know?".
  2. *Dictionary* with `messages` = an Array of one Dictionary: `role` = `user`, `text` =
     Provided Input.
  3. Post it to `/api/ask`; a good answer contains `"text"`. *Get Dictionary Value* `text` and
     *Show Result*.

## Inbox

Anything worth keeping goes into the hub's inbox (plan.md M39); Claude Code on the Mac files it
into Paperless and the Obsidian vault (the `file-inbox` skill, daily at 12:30 and on request).
Three ways in:

- **The Inbox page** (`/now/inbox`): photos or files with a line of context, or only the line.
- **The share sheet**: two Apple Shortcuts post to `/api/inbox` like the page does (no key: they
  send no Origin header, and the hub's writes are open on the LAN and tailnet). "Hub inbox"
  sends files (PDFs and photos, for Paperless), "Hub note" sends text only (links, places,
  contacts, a number), which becomes a vault note. The phone needs Tailscale on.

  **Hub inbox**, a new shortcut:
  1. Its details: Show in Share Sheet, receiving Images, PDFs and Files.
  2. *Ask for Input*, Text, "What is it?" (leave it empty for none).
  3. *Repeat with Each* item in Shortcut Input:
     *Get Details of Files*, File Extension, of Repeat Item; *If* it is `heic`: *Convert Image*
     (Repeat Item) to JPEG, *Set Variable* `file`; *Otherwise*: *Set Variable* `file` to Repeat
     Item. Then *Base64 Encode* `file` (Line Breaks: None), *Dictionary* with `name` (*Get
     Details of Files*, Name, of `file`) and `data` (the Base64 Encoded text), *Add to
     Variable* `files`.
  4. *Get Contents of URL* `https://<nas>.<tailnet>.ts.net/api/inbox`, method POST, request body
     JSON: `note` = Provided Input, `files` = the variable `files` (a List field set to it).
     If a List field takes no variable: an empty *Dictionary*, *Set Dictionary Value* `note`,
     then `files`, and send that as the request body File with the header
     `Content-Type: application/json`.
  5. *If* Contents of URL contains `"added"`: *Show Notification* "In the hub inbox";
     *Otherwise*: *Show Alert* with Contents of URL (the hub's reason, such as a file over
     25 MB, or the proxy's error while the hub restarts). Checked as text, since an answer
     that is not JSON makes *Get Dictionary Value* fail.

  **Hub note**, a second shortcut:
  1. Its details: Show in Share Sheet, receiving Contacts, Email Addresses, Locations, Maps
     Links, Phone Numbers, Safari Web Pages, Text and URLs; with no input: Ask For Text (so it
     also runs from the home screen).
  2. *Get Contacts from Input* (Shortcut Input). *If* Contacts has any value: *Get Details of
     Contacts* three times (Name, Phone Number, Email Address), a *Text* with
     `Contact: [Name]`, `Phone: [Phone Number]`, `Email: [Email Address]` on separate lines,
     *Set Variable* `shared`. *Otherwise*: a *Text* with only Shortcut Input (a link, a place's
     address and its Maps link, the selected text), *Set Variable* `shared`.
  3. *Ask for Input*, Text, "What is it?" (may stay empty).
  4. A *Text* with Provided Input, an empty line, then `shared`.
  5. *Get Contents of URL* as above, request body JSON with only `note` = that Text.
  6. The same answer check as step 5 above. A note holds at most 2,000 characters; the hub
     says so when it is longer.

  Other files (a `.vcf`, a `.docx`) are refused: the hub keeps only PDFs and photos, by their
  first bytes. An article to read later belongs in Readeck rather than the inbox.
- **Mail**: label a mail "Hub inbox" in Proton. Paperless takes its attachments, or the mail
  itself when it has none, tagged "Hub inbox", and takes the label off again (two mail rules,
  nas-docker `paperless/hub-inbox-rules.py`). Claude finds those documents with
  `mailed_documents` and files them with `file_mailed_document`, which only names and labels
  them and takes the tag off. This needs `PAPERLESS_API_KEY` to be allowed to change
  documents too. Make the label in Proton before running the script; the Bridge shows it as
  the folder `Labels/Hub inbox`.
- **The sweep** (once, plan.md M39 step 6): `paperless_documents` pages through every document
  in Paperless (labels by name, the link, the start of the text) and `paperless_document`
  gives one with its whole text, so Claude can write a vault note per thing. Both only read,
  with the same key, and need no write token. `relabel_document` (write token) tidies a
  document on the way: its title, date, correspondent, type or tags; it never deletes, and
  leaves documents still tagged "Hub inbox" to `file_mailed_document`.
- **Quick reference**: tag a document "Quick reference" in Paperless (a green card, a
  registration paper) and the filing skill keeps a copy beside its note in the vault, so it
  opens offline on every device. `quick_reference_documents` (read only) lists the tagged
  documents with a `url` each; `GET /api/inbox/quick-reference/{id}` serves the file (the
  archived PDF) and answers 404 for any document without the tag, so the rest of Paperless
  stays closed. Identity papers (document type "ID") are never served, tagged or not. Create
  the tag in Paperless once; until it exists nothing is listed.

## Replacing a wrong episode

Media's Recently added card (and its "An older episode" picker) has Wrong episode (plan.md
M41): after Replace in the confirm step the hub deletes the episode's file through Sonarr,
marks the grab behind it as failed (Sonarr blocklists that release) and starts a search. It
uses the Sonarr key the service tiles already have (`widgets.keys.sonarr`); nothing else to set
up. Things to know:

- **The delete is final.** Sonarr's recycle bin (Settings, Media Management) is off; turn it on
  there if a mistake should be undoable.
- **No grab, no blocklist.** A manual import, or history Sonarr has cleaned up, leaves nothing to
  mark failed: the file is still deleted and searched again, and the release may come back. The
  confirm step and the Replacing card say so.
- **Delayed torrents show as "Found one, waiting to download"**: a release held back by Sonarr's
  delay profile (6 hours for torrents since 2026-12-10) is in its queue at 0% until the wait is over.
- **Nothing found** after 30 minutes means no release was grabbed; the episode is then missing
  and Sonarr keeps looking through its RSS. The hub keeps checking it for a day.
- Claude can do the same: `find_episode` and `recent_episodes` over MCP give the id,
  `replace_episode` (behind the write token, marked destructive) replaces it, and on the Ask page
  it is a card with Confirm.
- The follow-up job is `episode-replace` (every minute); the library refresh is
  `media-library` (every 5 minutes). Both log only episode ids, never release names.

## Claude Code and the hub's MCP server

The hub answers MCP at `/mcp` (plan.md M33): read-only tools over what it already knows (the
train, calendar, reminders, weather and forecast, air, laundry, NAS, Docker, backups, media
and the episodes Sonarr added, services, websites, outside services and alerts), each trimmed
to what answers a question. The
calendar reads iCloud on the spot for any range other than today and tomorrow. Add it once on
the Mac, in the user-level config so the address stays out of this repo:

```bash
claude mcp add --transport http --scope user home-hub https://<nas>.<tailnet>.ts.net/mcp
```

It works on the LAN address too (`http://<nas LAN IP>:8083/mcp`). There is no login for
reading, like the rest of the hub; a request with an Origin header (any browser) gets a 403.

**Write tools** (lights, music, reminders, a test message, replacing a wrong episode) and the **developer tools** (plan.md
M34: a source's cached payload, the jobs, the hub's log, any container's log (redacted), the
deployed commit and the panels' state) come only with the write token, since logs and raw
payloads say more than the house's own tools:

1. Put a long random `MCP_WRITE_TOKEN` in the NAS's `.env` (`openssl rand -hex 32`), and the
   `mcp:` block from `config.yaml` in the NAS's config. Recreate the collector.
2. On the Mac, add the server again with the token as a header (remove it first:
   `claude mcp remove --scope user home-hub`):

   ```bash
   claude mcp add --transport http --scope user home-hub https://<nas>.<tailnet>.ts.net/mcp --header "Authorization: Bearer <MCP_WRITE_TOKEN>"
   ```

A wrong token is a 401 (not a quiet fall back to reading only). Claude Code asks before each
write tool call until you allow it; leave them unapproved.

## Port scan from outside

The house needs no open port (Tandoor and CouchDB go through the Cloudflare tunnel), and the NAS
page's Exposure card shows the proof: `.github/workflows/exposure-scan.yml` runs nightly on
GitHub, joins the tailnet as a temporary node, asks the hub for the current home IP, scans every
TCP port over the normal internet and posts the result back. The hub alerts on any open port, and
when no good scan came in for 48 hours. One-time setup:

1. **Tailscale policy** (admin console, Access controls): add the tag and let it reach only the
   hub's API, not the rest of the tailnet. If the policy still has the default allow-all rule,
   narrow that first, or the tagged node can reach everything.
   ```json
   "tagOwners": { "tag:exposure-scan": ["autogroup:admin"] },
   "grants": [ { "src": ["tag:exposure-scan"], "dst": ["<the NAS's tailnet IP>"], "ip": ["tcp:8000"] } ]
   ```
2. **Tailscale OAuth client** (Settings, OAuth clients): scope *Auth Keys: write*, tag
   `tag:exposure-scan`.
3. **GitHub secrets** (this repo, Settings, Secrets and variables, Actions): `TS_OAUTH_CLIENT_ID`,
   `TS_OAUTH_SECRET`, `HUB_URL` (`http://<the NAS's tailnet IP>:8000`) and `NOTIFY_KEY` (the
   hub's).
4. Run it once by hand (Actions, exposure-scan, Run workflow) and check the Exposure card.

## Desk panels (firmware)

The three ESP32-P4 panels run `panels/firmware` (ESP-IDF v5.5, LVGL 9, Waveshare's board
package). Each board is flashed **once** from the Mac over its **UART** USB-C port with a data
cable, with a build that carries the Wi-Fi details: the board saves them in its own storage.
After that it updates over Wi-Fi: CI builds the firmware (without Wi-Fi details, with the hub
address from the `PANEL_HUB_URL` GitHub secret, for example `http://<the hub's LAN IP>:8083`;
the build fails without it) into the dashboard image, the hub serves it under `/panels/`, and a
board with a different version installs it between 04:00 and 05:00 and restarts. A new firmware that cannot reach the hub
within 5 minutes goes back to the previous one by itself.
CI only builds the firmware when `panels/firmware` changed: otherwise it reuses the build in the
published dashboard image (same version, git's hash of the folder). After changing the
`PANEL_HUB_URL` secret, start the workflow by hand (Actions, collector, Run workflow) with
"rebuild_firmware" ticked; the version stays the same, so flash the boards or wait for the next
firmware change.

```bash
# once: esptool for flashing; the Wi-Fi details in an untracked file
cd panels && python3 -m venv .venv && .venv/bin/pip install esptool==5.6.0
cp firmware/sdkconfig.secrets.example firmware/sdkconfig.secrets   # then fill it in, hub address too

# build (PANEL_VERSION: the version the board reports and compares with the hub's;
# CI uses git's hash of panels/firmware, so a push that leaves it alone changes nothing)
cd panels/firmware && docker run --rm --platform linux/amd64 -e PANEL_VERSION=dev \
  -v "$PWD":/project -w /project espressif/idf:v5.5.6 idf.py build

# before the first flash of a board: its chip revision, and a backup of the factory flash
# (2 MB at a time: long reads over this link break off)
.venv/bin/esptool --port /dev/cu.usbmodem… flash-id
.venv/bin/esptool --port /dev/cu.usbmodem… --baud 921600 read-flash <offset> 0x200000 part.bin

# flash
cd panels/firmware/build && ../../.venv/bin/esptool --chip esp32p4 --port /dev/cu.usbmodem… \
  --baud 460800 --before default-reset --after hard-reset write-flash @flash_args


# a screenshot of what a panel shows, as a PNG (opening the port restarts the panel;
# the script waits until it has the hub's answer); a last argument of 1, 2, ... turns to a
# later screen first ("next" on the console), and the screen is held while it is captured
panels/.venv/bin/pip install pillow==12.3.0   # once
panels/.venv/bin/python panels/tools/shot.py /dev/cu.usbmodem… screen.png [1]

# install the hub's firmware now instead of at night: "Update now" in Settings, Desk panels
# (within a minute, no cable), or over the cable ("update" on the console)
panels/.venv/bin/python panels/tools/update.py /dev/cu.usbmodem…

# the panel fonts: Instrument Sans as LVGL bitmap fonts (writes firmware/main/fonts/*.c)
cd panels/firmware/fonts && ./make-fonts.sh
```

The panel's console (logs, screenshots) runs at **921600 baud**; only the boot ROM's first lines
are at 115200. The glows are alpha-only images from `firmware/images/make-glows.py`.

Every board runs the same build and asks the hub by its MAC address (the one esptool prints,
written on its back). A new board shows "Which panel is this?" with its MAC; choose its panel in
the hub under Settings, Desk panels.

A board that hangs with its USB-C port at the bottom (the Door panel, plan.md M32) gets
"Upside down" in the same place: the hub tells the board with its next answer, and the board
keeps it in its storage and restarts once to turn its picture (and its touch) 180°. A
screenshot with `shot.py` shows the picture before it is turned, so it looks the same either
way.

The boards have an ESP32-P4 **v1.3**: the firmware is built for revisions below 3.0, and a build
for v3.x chips does not boot on them (nor the other way round). Wi-Fi goes through the ESP32-C6,
which keeps its factory ESP-Hosted image (0.0.0): the firmware keeps ESP-Hosted's packet buffers
in internal RAM and uses its streaming receive, as that old image needs.

The panels turn their picture a quarter, which the LVGL adapter does with the P4's PPA. ESP-IDF
v5.5.6's PPA driver can hang on such a rotated frame and freeze the display for good, so the
project carries a patched copy in `firmware/components/esp_driver_ppa` (Espressif's own temporary
fix; ESP-IDF builds a project's component instead of its own of the same name). Its README says
when it can go. After adding or removing a project component, run `idf.py reconfigure` once, or
an existing build keeps using the old one.

Every 30 seconds a panel logs a `health` line on its console: internal RAM, whether LVGL still
runs and draws, and where the rotation is.

On the bench the console also takes `hold`, `next`, `swipe left` / `swipe right` (Home),
`tap X Y` and `press X Y` (a touch or a long press at a point of the picture as it is shown),
and `save N` (save headline N to Readeck). The panels darken when every living room light is
off (the hub's `dim`), with a black layer over the screen; the backlight stays at full. LVGL
allocates in PSRAM (`firmware/main/lvgl_memory.c`), which keeps internal RAM for Wi-Fi: if the
`health` line shows internal RAM below about 30 kB, Wi-Fi buffers start to fail.
