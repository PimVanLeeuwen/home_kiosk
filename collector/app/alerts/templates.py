"""Editable message templates: the wording of every message the hub sends.

A template is Telegram text with `{placeholders}` and a few HTML tags (<b>,
<i>, <u>, <s>, <code>, <pre>, <blockquote> or <blockquote expandable>, which
Telegram shows folded until tapped, and <a href="{placeholder}">: a link's
address only ever comes from the hub's own values). Placeholder values are
escaped; everything else in the template is escaped too, except those tags. A
block placeholder (holdings, volumes, ...) repeats a line template of its own,
joined by a separator.

Only your changes are stored (setting "templates", {id: text}); without one
the built-in text applies, which gives exactly the messages from before this
existed. A line that holds a placeholder and renders empty (or only empty
inline tags) is left out, so an empty body or block leaves no blank line behind.
"""

from __future__ import annotations

import html
import re
from dataclasses import dataclass, field
from typing import Any

from ..store import Store
from . import core

SETTING = "templates"
MAX_TEXT = 2000
MAX_MESSAGE = 4096  # Telegram's limit
TAGS = ("b", "i", "u", "s", "code", "pre", "blockquote", "a")
# The only attributes: a folded quote, and a link whose address is a placeholder.
_ATTR = r'( expandable| href="\{[a-z_]+\}")?'

PLACEHOLDER = re.compile(r"\{([a-z_]+)\}")
_ESCAPED_TAG = re.compile(r"&lt;(/?)(" + "|".join(TAGS) + r")" + _ATTR + r"&gt;")
_TAG = re.compile(r"<(/?)([a-z]+)" + _ATTR + r">")
# Telegram refuses a message with formatting inside a <pre> block.
_TAG_IN_PRE = re.compile(r"<pre>(?:(?!</pre>).)*<(?!/pre>)", re.S)
# ... and code, a <pre> or another quote inside a quote (bold and the like are fine).
_BLOCK_IN_QUOTE = re.compile(
    r"<blockquote[^>]*>(?:(?!</blockquote>).)*<(?:code|pre|blockquote)\b", re.S)
# A line left with nothing but inline tags, such as "<i></i>" for a missing note,
# or an empty quote; never <pre>, which spans lines.
_EMPTY_LINE = re.compile(r"(?:</?(?:b|i|u|s|code)>|<blockquote(?: expandable)?></blockquote>|\s)*")
# Blank lines left at the edges of a <pre> block by an empty block placeholder.
_PRE_EDGES = re.compile(r"<pre>\s+|\s+</pre>")
# Placeholders that were renamed or dropped, for texts saved before.
_RENAMED = (("{icon} ", "<b>{level}</b> · "), ("{icon}", "<b>{level}</b>"),
            ("{dot} ", ""), ("{dot}", ""))


@dataclass(frozen=True)
class Block:
    template: str  # the line template repeated per item
    joiner: str = "\n"


@dataclass(frozen=True)
class Template:
    group: str
    label: str
    description: str
    default: str
    # name -> (what it is, sample value); blocks take a list of item values.
    placeholders: dict[str, tuple[str, Any]]
    blocks: dict[str, Block] = field(default_factory=dict)
    # Messages only: where a test goes, and the severity of the sample.
    category: str = ""
    severity: core.Severity = "info"
    # Line templates: the message they are part of.
    parent: str = ""

    @property
    def is_line(self) -> bool:
        return bool(self.parent)


LEVEL = ("level", ("The severity: ERROR, WARNING, OK or INFO", None))


def _msg(group: str, label: str, description: str, default: str, category: str,
         severity: core.Severity, placeholders: dict[str, tuple[str, Any]],
         blocks: dict[str, Block] | None = None) -> Template:
    return Template(group, label, description, default, dict([LEVEL]) | placeholders,
                    blocks or {}, category, severity)


def _line(group: str, label: str, description: str, default: str, parent: str,
          placeholders: dict[str, tuple[str, Any]]) -> Template:
    return Template(group, label, description, default, placeholders, parent=parent)


RULES = "Alert rules"
REPORTS = "Reports"
NAS = "From the NAS"
TRAIN = "Your train"

CATALOG: dict[str, Template] = {
    # --- alert rules ---------------------------------------------------------------
    "disk_space": _msg(
        RULES, "Disk space", "A storage pool above the Disk space threshold.",
        "<b>{level}</b> · <b>{pool} is {used_pct}% full</b>\n"
        "{free} left of {total}", "rules", "warning",
        {"pool": ("Pool name", "volume2"), "used_pct": ("Percentage used", "92"),
         "free": ("Space left", "1,4 TB"), "total": ("Pool size", "17,9 TB")}),
    "storage_box": _msg(
        RULES, "Storage box space", "The Hetzner storage box above the threshold.",
        "<b>{level}</b> · <b>The storage box is {used_pct}% full</b>\n"
        "{free} left of {total}", "rules", "warning",
        {"used_pct": ("Percentage used", "86"), "free": ("Space left", "150,0 GB"),
         "total": ("Box size", "1,1 TB")}),
    "token_expiry": _msg(
        RULES, "GitHub token expiry", "A GitHub token for Repos and the mirror expires soon.",
        "<b>{level}</b> · <b>GitHub token for {owners} {when}</b>\n"
        "Valid until {date}. Make a new one on GitHub and put it in the hub's .env on the NAS.",
        "rules", "warning", {"owners": ("The owners it reads", "Mine and GEWIS"),
                             "when": ("expires in … days, or expired on …", "expires in 13 days"),
                             "date": ("Expiry date", "Sat 21 Nov 2026")}),
    "ups_outage": _msg(
        NAS, "Power cut", "Sent once after a power cut, when Telegram can be reached again.",
        "<b>{level}</b> · <b>Power cut of {duration}</b>\n"
        "From {start} to {end}, the UPS went down to {lowest}%.\n{stopped}",
        "rules", "warning",
        {"duration": ("How long it lasted", "39 min"),
         "start": ("When it began", "Tue 06 Oct 10:02"),
         "end": ("When power was back", "10:41"), "lowest": ("Lowest battery charge", "62"),
         "stopped": ("A note when the NAS stopped its services at 15%, else empty", "")}),
    "exposure_unexpected": _msg(
        RULES, "Exposure audit", "A public hostname leads to the house but is not allowed.",
        "<b>{level}</b> · <b>{hostname} is public</b>\n"
        "{how}; it {answer}. Only the hostnames in config.yaml may be public.",
        "rules", "error",
        {"hostname": ("The public hostname", "immich.example.com"),
         "how": ("How it leads to the house", "A tunnel route to http://192.168.1.10:2283"),
         "answer": ("What it answered", "answers with 200")}),
    "port_open": _msg(
        RULES, "Open port", "A port on the home IP answered the scan from outside.",
        "<b>{level}</b> · <b>Port {port} is open on the home IP</b>\n"
        "Found by the nightly scan from outside ({ports_checked} ports). Check the router's "
        "port forwards and UPnP.",
        "rules", "error", {"port": ("The open TCP port", "32400"),
                           "ports_checked": ("How many ports were scanned", "65535")}),
    "port_scan_missing": _msg(
        RULES, "Port scan missing", "No good scan from outside for too long.",
        "<b>{level}</b> · <b>No port scan from outside in {hours} h</b>\n"
        "Last good scan: {last}\n{error}",
        "rules", "warning", {"hours": ("The rule's limit", "48"),
                             "last": ("When it last worked", "Thu 08 Oct 04:21"),
                             "error": ("The last error, if any", "Home IP not found")}),
    "apple_offline": _msg(
        RULES, "Apple device offline",
        "An Apple TV or HomePod has not answered for the set minutes.",
        "<b>{level}</b> · <b>{device} is offline</b>\n"
        "Not answering in the {room} for {minutes} min.",
        "rules", "warning",
        {"device": ("The Apple TV or HomePod", "Badkamer"),
         "room": ("Its room", "Bathroom"),
         "minutes": ("How long it has been quiet", "10")}),
    "adguard_down": _msg(
        RULES, "AdGuard not answering",
        "AdGuard Home has not answered for the set minutes: no ad blocking in the house.",
        "<b>{level}</b> · <b>AdGuard is not answering</b>\n"
        "{why} for {minutes} min. The house looks names up through Quad9, without blocking.",
        "rules", "warning",
        {"why": ("Which part fails", "DNS lookups get no answer"),
         "minutes": ("How long it has failed", "5")}),
    "desk_panel_quiet": _msg(
        RULES, "Desk panel quiet",
        "A desk panel board has not asked the hub for the set minutes.",
        "<b>{level}</b> · <b>The {panel} panel is quiet</b>\n"
        "Board {mac} has not asked the hub for {minutes} min: off, out of Wi-Fi reach, or stuck.",
        "rules", "warning",
        {"panel": ("Which panel", "Now"),
         "mac": ("The board's MAC address, as on its back", "e8:f6:0a:e4:42:b0"),
         "minutes": ("How long it has been quiet", "10")}),
    "outside_incident": _msg(
        RULES, "Outside service", "An outside service reports a problem on a part the house uses.",
        "<b>{level}</b> · <b>{service}: {what}</b>\n"
        "{state} on their status page.\n{url}",
        "rules", "warning",
        {"service": ("The service", "Cloudflare"),
         "what": ("The incident's title", "Tunnel errors in Western Europe"),
         "state": ("Degraded or Outage", "Degraded"),
         "url": ("The incident on the status page", "https://stspg.io/abc123")}),
    "train_late": _msg(
        TRAIN, "Train late",
        "The morning train is late (from the set minutes, again when it gets worse).",
        "<b>{level}</b> · <b>The {time} is {delay} min late</b>\n"
        "{name} now leaves at {new_time} from platform {track}.",
        "train", "warning",
        {"time": ("Its planned departure", "07:16"), "name": ("The train", "IC 3522"),
         "delay": ("Minutes late", 6), "new_time": ("Its expected departure", "07:22"),
         "track": ("The platform", "6")}),
    "train_cancelled": _msg(
        TRAIN, "Train cancelled", "The morning train does not run.",
        "<b>{level}</b> · <b>{day}: the {time} does not run</b>\n{name} is cancelled. {next}",
        "train", "warning",
        {"day": ("Today, or Tomorrow the evening before", "Tomorrow"),
         "time": ("Its planned departure", "07:16"), "name": ("The train", "IC 3522"),
         "next": ("The next direct train, or that there is none",
                  "Next direct train: 07:46 from platform 6, arrives 08:58.")}),
    "train_missing": _msg(
        TRAIN, "Train not in the planner", "NS's planner no longer lists the morning train.",
        "<b>{level}</b> · <b>{day}: the {time} is not in NS's planner</b>\n"
        "It may be cancelled; check the NS app. {next}",
        "train", "warning",
        {"day": ("Today, or Tomorrow the evening before", "Tomorrow"),
         "time": ("Its planned departure", "07:16"),
         "next": ("The next direct train, or that there is none",
                  "Next direct train: 07:46 from platform 6, arrives 08:58.")}),
    "train_track": _msg(
        TRAIN, "Platform change", "The morning train leaves from another platform.",
        "<b>{level}</b> · <b>The {time} leaves from platform {new}</b>\nNot platform {old}.",
        "train", "warning",
        {"time": ("Its planned departure", "07:16"), "old": ("The planned platform", "6"),
         "new": ("The new platform", "4")}),
    "train_stops": _msg(
        TRAIN, "Stops cancelled", "The morning train skips stops on the way.",
        "<b>{level}</b> · <b>{day}: the {time} does not stop at {stops}</b>",
        "train", "warning",
        {"day": ("Today, or Tomorrow the evening before", "Tomorrow"),
         "time": ("Its planned departure", "07:16"),
         "stops": ("The skipped stops", "Rotterdam Centraal")}),
    "train_disruption": _msg(
        TRAIN, "Disruption on the route",
        "NS reports a disruption or works on the train's stretch.",
        "<b>{level}</b> · <b>{day}, on your route: {title}</b>\n{text}\n{until}",
        "train", "warning",
        {"day": ("Today, or Tomorrow the evening before", "Tomorrow"),
         "title": ("NS's title", "Utrecht - Amsterdam."),
         "text": ("What happens, in NS's words", "Door werkzaamheden rijden er minder treinen."),
         "until": ("NS's expected end, or empty", "Dit duurt tot ongeveer 10:00 uur.")}),
    "smart_failing": _msg(
        RULES, "Disk failing (SMART)", "Scrutiny marks a disk as failed.",
        "<b>{level}</b> · <b>Disk {disk} is failing (SMART)</b>\n"
        "Check Scrutiny and plan a replacement.",
        "rules", "error", {"disk": ("Disk name", "sdb")}),
    "smart_warning": _msg(
        RULES, "Disk SMART warning", "Scrutiny has warnings for a disk.",
        "<b>{level}</b> · <b>Disk {disk} has SMART warnings</b>\n"
        "Check Scrutiny.", "rules", "warning",
        {"disk": ("Disk name", "sdb")}),
    "container_unhealthy": _msg(
        RULES, "Container unhealthy", "A running container failing its health check.",
        "<b>{level}</b> · <b>{name} is unhealthy</b>\nfor {minutes} min", "rules", "warning",
        {"name": ("Container name", "immich_server"), "minutes": ("Minutes so far", "6")}),
    "container_down": _msg(
        RULES, "Service down", "A service from the catalog whose container is not running.",
        "<b>{level}</b> · <b>{service} is down</b>\n"
        "container {container}: {state}", "rules", "error",
        {"service": ("Service name", "Jellyfin"), "container": ("Container name", "jellyfin"),
         "state": ("Container state", "exited")}),
    "container_restarting": _msg(
        RULES, "Container restarting", "A container that keeps restarting.",
        "<b>{level}</b> · <b>{name} keeps restarting</b>\n"
        "{count} restarts in {window} min", "rules",
        "warning", {"name": ("Container name", "tandoor"), "count": ("Restarts", "4"),
                    "window": ("Window in minutes", "10")}),
    "backup_missing": _msg(
        RULES, "Backup missing", "No successful backup of a volume for too long.",
        "<b>{level}</b> · <b>No successful backup of {volume} in {hours} h</b>\n"
        "Last success: {last_success}", "rules", "error",
        {"volume": ("Volume, or \"the NAS\"", "volume3"), "hours": ("The rule's limit", "26"),
         "last_success": ("When it last worked", "Fri 02 Oct 03:23")}),
    "mirror_missing": _msg(
        RULES, "GitHub mirror missing", "No complete GitHub mirror for too long.",
        "<b>{level}</b> · <b>No complete GitHub mirror in {hours} h</b>\n"
        "Last success: {last_success}",
        "rules", "error", {"hours": ("The rule's limit", "26"),
                           "last_success": ("When it last worked", "Fri 02 Oct 02:01")}),
    "incoming_missing": _msg(
        RULES, "Incoming backup missing",
        "Nothing arrived from a machine that backs up to this NAS for too long.",
        "<b>{level}</b> · <b>No backup from {source} in {days} days</b>\n"
        "Last arrived: {last_change}\n{error}",
        "rules", "error", {"source": ("The sending machine", "Family NAS"),
                           "days": ("Its limit in days", "3"),
                           "last_change": ("When something last arrived", "Fri 02 Oct 23:10"),
                           "error": ("Why the folder cannot be read, if so",
                                     "PermissionError 13")}),
    "dump_missing": _msg(
        RULES, "Database dump failed", "A database's newest dump failed, or none is recent.",
        "<b>{level}</b> · <b>No good dump of the {database} database</b>\n"
        "Last success: {last_success}\n{error}",
        "rules", "error", {"database": ("Database", "Ghostfolio"),
                           "last_success": ("When it last worked", "Fri 02 Oct 02:30"),
                           "error": ("The error, if any", "pg_dump: connection refused")}),
    "restore_check": _msg(
        RULES, "Restore check", "The monthly restore check failed, or none passed recently.",
        "<b>{level}</b> · <b>Restore check failed, or none passed in {days} days</b>\n"
        "Last good check: {last_verified}\n{error}",
        "rules", "error", {"days": ("The rule's limit in days", "45"),
                           "last_verified": ("When it last passed", "Thu 01 Oct 05:02"),
                           "error": ("What failed, if anything",
                                     "ghostfolio: pg_restore failed")}),
    "portfolio_move": _msg(
        RULES, "Portfolio move", "The portfolio moved more than the threshold today.",
        "<b>{level}</b> · <b>Portfolio moved {move} today</b>\nNow € {value}", "portfolio", "info",
        {"move": ("Signed move", "−3,4%"), "value": ("Total value", "9.119")}),
    "resolved": _msg(
        RULES, "Resolved", "Sent when an alert's problem is gone.",
        "<b>{level}</b> · <b>Resolved: {title}</b>\nafter {duration}", "rules", "ok",
        {"title": ("The alert's first line", "volume2 is 92% full"),
         "duration": ("How long it lasted", "2 h 5 min")}),
    # --- reports -------------------------------------------------------------------
    "portfolio_report": _msg(
        REPORTS, "Portfolio report", "The weekday morning and evening report.",
        "<b>{title}</b> · {when}\n<b>{total}</b>  {change} ({change_pct}) today\n"
        "<pre>{holdings}\n\n{indices}</pre>\n{notes}\n{stale_note}",
        "portfolio", "info",
        {"title": ("Morning report or Evening report", "Morning report"),
         "when": ("Date and time", "Mon 05 Oct, 08:30"), "total": ("Total value", "€ 9.119"),
         "change": ("Today's change", "+€ 84,20"),
         "change_pct": ("Today's change in %", "+0,93%"),
         "holdings": ("One row per holding, in a table", [
             {"symbol": "VWRL   ", "pct": "+1,12%", "change": "+€ 61,30"},
             {"symbol": "NVDA   ", "pct": "−0,40%", "change": " −€ 4,10"}]),
         "indices": ("One row per index, in the same table", [
             {"label": "S&P 500", "pct": "+0,52%"},
             {"label": "AEX    ", "pct": "+0,31%"}]),
         "notes": ("Why the big movers moved, one line each (AI, Market notes)", [
             {"symbol": "VWRL", "note": "Rose with world markets as US inflation came in "
                                        "lower than expected."}]),
         "stale_note": ("Only when Ghostfolio is not answering", [])},
        {"holdings": Block("portfolio_holding"), "indices": Block("portfolio_index"),
         "notes": Block("portfolio_note"), "stale_note": Block("portfolio_stale")}),
    "portfolio_note": _line(
        REPORTS, "Portfolio report: market note",
        "Why a big mover moved (more than 1%, at most two), from the news feeds (AI).",
        "<i>{symbol}</i> · {note}", "portfolio_report",
        {"symbol": ("Ticker", "VWRL"),
         "note": ("Claude's sentence",
                  "Rose with world markets as US inflation came in lower than expected.")}),
    "portfolio_holding": _line(
        REPORTS, "Portfolio report: holding row",
        "One table row per holding, best first. The values are padded to line up.",
        "{symbol}  {pct}  {change}", "portfolio_report",
        {"symbol": ("Ticker", "VWRL   "), "pct": ("Today in %", "+1,12%"),
         "change": ("Today in euro", "+€ 61,30")}),
    "portfolio_index": _line(
        REPORTS, "Portfolio report: index row",
        "One table row per index, under the holdings. The values are padded to line up.",
        "{label}  {pct}", "portfolio_report",
        {"label": ("Index", "S&P 500"), "pct": ("Today in %", "+0,52%")}),
    "portfolio_stale": _line(
        REPORTS, "Portfolio report: old figures", "Added when Ghostfolio is not answering.",
        "<i>Figures from {as_of}; Ghostfolio is not answering.</i>", "portfolio_report",
        {"as_of": ("When the figures are from", "Mon 18:30")}),
    "mirror_failed": _msg(
        REPORTS, "GitHub mirror failed", "A nightly mirror run with failures.",
        "<b>{level}</b> · <b>GitHub mirror failed</b>\n"
        "{problems}\nSee the Backups page", "backup", "error",
        {"problems": ("What failed, one per line",
                      "Hubble-Community-Cafe/pos-app: Token refused (401)")}),
    # --- from the NAS --------------------------------------------------------------
    "backup_ok": _msg(
        NAS, "Backup succeeded", "The nightly rclone backup to Hetzner, all volumes OK.",
        "<b>{level}</b> · <b>NAS backup done</b>\n{volumes}\n{minutes} min", "backup", "ok",
        {"minutes": ("How long it took", "23"),
         "volumes": ("One line per volume", [
             {"status": "OK", "name": "volume1", "label": "docker"},
             {"status": "OK", "name": "volume3", "label": "files"}])},
        {"volumes": Block("backup_volume")}),
    "backup_failed": _msg(
        NAS, "Backup failed", "The nightly rclone backup, with a failed volume.",
        "<b>{level}</b> · <b>NAS backup failed</b>\n{volumes}\n{minutes} min, see the Backups page",
        "backup", "error",
        {"minutes": ("How long it took", "23"),
         "volumes": ("One line per volume", [
             {"status": "OK", "name": "volume1", "label": "docker"},
             {"status": "FAILED", "name": "volume3", "label": "files"}])},
        {"volumes": Block("backup_volume")}),
    "backup_volume": _line(
        NAS, "Backup: volume line", "One line per volume, in both backup messages.",
        "{name} ({label}): {status}", "backup_ok",
        {"status": ("OK or FAILED", "OK"), "name": ("Volume", "volume1"),
         "label": ("What is on it", "docker")}),
    "watchtower": _msg(
        NAS, "Watchtower updates", "Watchtower's nightly report, when it updated something.",
        "<b>{level}</b> · <b>Watchtower{where}: {scanned} scanned, {updated_count} updated, "
        "{failed_count} failed</b>\n{updated}\n{failed}", "updates", "info",
        {"where": ("\" on\" and the machine, for a report not from the NAS", " on proxmox"),
         "scanned": ("Containers checked", "24"), "updated_count": ("Updated", "2"),
         "failed_count": ("Failed", "1"),
         "updated": ("One line per updated container", [
             {"name": "sonarr", "image": "lscr.io/linuxserver/sonarr:latest",
              "versions": "4.0.9.2244-ls255 → 4.0.10.2544-ls256",
              "note": "Fixes imports from some indexers and speeds up the calendar. "
                      "Nothing to do."},
             {"name": "readeck", "image": "codeberg.org/readeck/readeck:latest"}]),
         "failed": ("One line per failed container", [
             {"name": "bazarr", "error": "pull access denied"}])},
        {"updated": Block("watchtower_updated"), "failed": Block("watchtower_failed")}),
    "briefing": _msg(
        REPORTS, "Morning digest",
        "Weekdays at 06:30: the night and the day ahead, opened by Claude (AI).",
        "<b>Morning briefing · {day}</b>\n{paragraph}\n\n<b>Your day</b>\n{your_day}\n\n"
        "<b>{markets}</b>\n{market_lines}\n<blockquote expandable>{holdings}</blockquote>\n\n"
        "<b>{news}</b>\n{stories}\n\n"
        "<b>House</b>\n{house}\n\n<b>{overnight}</b>\n{held}",
        "briefing", "info",
        {"day": ("The weekday", "Thursday"),
         "paragraph": ("Claude's opening: what matters most today",
                       "Works on your route mean fewer trains, so allow extra time; dry "
                       "until 16:00."),
         "your_day": ("The train, today's agenda and the weather, one line each", [
             {"label": "Train", "text": "07:16 to Rotterdam Centraal, on time, platform 4"},
             {"label": "Works", "text": "on your route: Door werkzaamheden rijden er minder "
                                        "treinen. Dit duurt tot ongeveer 10:00 uur."},
             {"label": "09:30", "text": "Stand-up"},
             {"label": "Weather", "text": "8 °C now, Half bewolkt; 7 to 12 °C today; rain "
                                          "likely from 16:00"}]),
         "house": ("Open alerts, the backup, storage, disks and updates, one line each", [
             {"label": "WARNING", "text": "volume2 is 91% full"},
             {"label": "Backup", "text": "finished at 03:41"},
             {"label": "Disks", "text": "all healthy"},
             {"label": "Updated", "text": "sonarr"}]),
         "markets": ("The Markets heading; empty without portfolio data",
                     "Markets · last session"),
         "market_lines": ("The portfolio's move, the best and worst holding, the indices", [
             {"label": "Portfolio", "text": "€ 9.119, +€ 84,20 (+0,93%)"},
             {"label": "Best", "text": "NVDA +2,10% (+€ 30,10)"},
             {"label": "Worst", "text": "VWRL −0,40% (−€ 4,10)"},
             {"label": "Indices", "text": "S&P 500 +0,52%, AEX +0,31%"}]),
         "holdings": ("Every holding, folded until tapped", [
             {"symbol": "NVDA", "pct": "+2,10%", "change": "+€ 30,10"},
             {"symbol": "VWRL", "pct": "−0,40%", "change": "−€ 4,10"}]),
         "news": ("The News heading; empty without recent headlines", "News · top stories"),
         "stories": ("The first three stories, linked, as on the News page", [
             {"url": "https://nos.nl/artikel/1", "title": "Kabinet presenteert begroting",
              "sources": "NOS and 2 more",
              "story": "Het kabinet verlaagt de belasting voor middeninkomens."}]),
         "overnight": ("What quiet hours held, counted; empty after a quiet night. With it "
                       "here, no \"While you slept\" follows at 07:00",
                       "Overnight · 1 warning, 3 OK"),
         "held": ("One line per held warning or error", [
             {"level": "WARNING", "title": "volume2 is 91% full"}])},
        {"your_day": Block("briefing_item"), "market_lines": Block("briefing_item"),
         "holdings": Block("briefing_holding"), "house": Block("briefing_item"),
         "stories": Block("briefing_story"), "held": Block("briefing_held")}),
    "briefing_story": _line(
        REPORTS, "Morning digest: story",
        "One of the top stories: its linked title and sources, then Claude's sentence when "
        "more than one feed has it.",
        '<b>·</b> <a href="{url}">{title}</a> · {sources}\n<i>{story}</i>', "briefing",
        {"url": ("The lead article's address (only for the link)", "https://nos.nl/artikel/1"),
         "title": ("The lead article's title", "Kabinet presenteert begroting"),
         "sources": ("Its feed, and how many others have it", "NOS and 2 more"),
         "story": ("Claude's sentence on the story (Grouped headlines), or empty",
                   "Het kabinet verlaagt de belasting voor middeninkomens.")}),
    "briefing_holding": _line(
        REPORTS, "Morning digest: holding",
        "One line per holding in the folded Markets table, best first. Telegram allows no "
        "<code> or <pre> in a quote, so the columns do not line up.",
        "<b>{symbol}</b> {pct} · {change}", "briefing",
        {"symbol": ("Ticker", "NVDA"), "pct": ("The last session in %", "+2,10%"),
         "change": ("The last session in euro", "+€ 30,10")}),
    "briefing_item": _line(
        REPORTS, "Morning digest: section line",
        "One line in Your day and House: a short label and what it says.",
        "<i>{label}</i> · {text}", "briefing",
        {"label": ("Train, Works, 09:30, Weather, Backup, WARNING, ...", "Backup"),
         "text": ("What it says", "finished at 03:41")}),
    "briefing_held": _line(
        REPORTS, "Morning digest: overnight line",
        "One line per warning or error held in quiet hours; the rest are only counted.",
        "{level} · {title}", "briefing",
        {"level": ("WARNING or ERROR", "WARNING"),
         "title": ("The message's first line", "volume2 is 91% full")}),
    "explainer": _msg(
        RULES, "Alert explainer",
        "A minute after a container alert: the likely cause and what to try first (AI), as a "
        "reply to the alert.",
        "<b>Likely cause</b> · {container}\n{cause}\n<b>Try first</b>\n{steps}",
        "rules", "info",
        {"container": ("The container", "tracearr"),
         "cause": ("The likely cause, from its logs (AI)",
                   "The database ran out of disk space: every start ends with \"No space left "
                   "on device\"."),
         "steps": ("One line per thing to try", [
             {"n": 1, "step": "Free space on volume2 (the downloads folder is the largest)."},
             {"n": 2, "step": "Then restart tracearr-db; tracearr follows by itself."}])},
        {"steps": Block("explainer_step")}),
    "explained": _msg(
        RULES, "Warnings explained",
        "The reply to the briefing's \"Explain warnings\" button: each open alert, what it "
        "means and what to try (AI).",
        "<b>Open alerts, explained</b>\n\n{alerts}", "rules", "info",
        {"alerts": ("One block per open alert", [
            {"title": "TransIP: incident", "cause": "TransIP reports an outage on its side; "
             "your sites and mail there may answer slowly or not at all.",
             "todo": "Nothing to do here; it should pass when TransIP fixes it."},
            {"title": "volume2 is 91% full", "cause": "The downloads pool is nearly full, "
             "which will stop new downloads and can break the containers writing there.",
             "todo": "Clear finished downloads or move media to volume1."}])},
        {"alerts": Block("explained_alert", joiner="\n\n")}),
    "explained_alert": _line(
        RULES, "Warnings explained: alert", "One open alert: its title, what it means, what "
        "to try.", "<b>{title}</b>\n{cause}\n<i>Try</i> · {todo}", "explained",
        {"title": ("The alert's first line", "volume2 is 91% full"),
         "cause": ("What it means and its likely cause (AI)",
                   "The downloads pool is nearly full."),
         "todo": ("What to try first (AI)", "Clear finished downloads.")}),
    "explained_none": _msg(
        RULES, "Warnings explained: nothing open",
        "The reply to \"Explain warnings\" when every alert has resolved since the briefing.",
        "Nothing is open any more.", "rules", "info", {}),
    "explainer_step": _line(
        RULES, "Alert explainer: step", "One line per thing to try first.",
        "{n}. {step}", "explainer",
        {"n": ("Its number", "1"), "step": ("What to try", "Free space on volume2.")}),
    "pinned_breaking": _msg(
        NAS, "Pinned image: breaking changes",
        "A newer release of an image pinned to its version needs care before updating (AI).",
        "<b>{level}</b> · <b>{app}: read before updating to {latest}</b>\n"
        "You run {current}.\n<i>{note}</i>\n{url}", "updates", "warning",
        {"app": ("The app", "immich"), "current": ("The pinned version", "v3.3.1"),
         "latest": ("The newest release", "v3.4.0"),
         "note": ("What to do, from the release notes (AI)",
                  "v3.4.0 moves the machine-learning settings into the admin page; set them "
                  "again after updating."),
         "url": ("The newest release's page",
                 "https://github.com/immich-app/immich/releases/tag/v3.4.0")}),
    "watchtower_updated": _line(
        NAS, "Watchtower: updated line", "One line per updated container.",
        "Updated {name} ({image})\n{versions}\n<i>{note}</i>", "watchtower",
        {"name": ("Container", "sonarr"), "image": ("Image", "lscr.io/linuxserver/sonarr:latest"),
         "versions": ("From and to version, when the image says", "4.0.9 → 4.0.10"),
         "note": ("What changed and whether to act (AI, Settings, AI)",
                  "Fixes imports from some indexers. Nothing to do.")}),
    "watchtower_failed": _line(
        NAS, "Watchtower: failed line", "One line per container that failed to update.",
        "Failed {name}: {error}", "watchtower",
        {"name": ("Container", "bazarr"), "error": ("Watchtower's error", "pull access denied")}),
    "kuma": _msg(
        NAS, "Uptime Kuma", "A monitor going down, up, pending or into maintenance.",
        "<b>{level}</b> · <b>{monitor} {state}</b>\n{message}", "uptime", "error",
        {"monitor": ("Monitor name", "Jellyfin"),
         "state": ("is down, is up, is pending, is in maintenance", "is down"),
         "message": ("Kuma's message", "connect ECONNREFUSED 192.168.1.10:8096")}),
}


class TemplateError(ValueError):
    """A template that cannot be saved, with a message fit for the form."""


# --- storage ----------------------------------------------------------------------------


def _migrate(text: str) -> str:
    for old, new in _RENAMED:
        text = text.replace(old, new)
    return text


def overrides(store: Store) -> dict[str, str]:
    return {tid: _migrate(text) for tid, text in core.get_setting(store, SETTING, {}).items()}


def text_of(store: Store | None, template_id: str, drafts: dict[str, str] | None = None) -> str:
    if drafts and template_id in drafts:
        return drafts[template_id]
    saved = overrides(store) if store is not None else {}
    return saved.get(template_id, CATALOG[template_id].default)


def save(store: Store, template_id: str, text: str) -> None:
    check(template_id, text)
    saved = overrides(store)
    if text == CATALOG[template_id].default:
        saved.pop(template_id, None)
    else:
        saved[template_id] = text
    core.put_setting(store, SETTING, saved)


def reset(store: Store, template_id: str) -> None:
    saved = overrides(store)
    saved.pop(template_id, None)
    core.put_setting(store, SETTING, saved)


# --- rendering --------------------------------------------------------------------------


def _escape_template(text: str) -> str:
    return _ESCAPED_TAG.sub(r"<\1\2\3>", html.escape(text, quote=False))


def _render(store: Store | None, template_id: str, values: dict[str, Any],
            drafts: dict[str, str] | None) -> str:
    template = CATALOG[template_id]
    text = text_of(store, template_id, drafts)
    lines = []
    for line in _escape_template(text).split("\n"):
        had_placeholder = False

        def fill(match: re.Match[str]) -> str:
            nonlocal had_placeholder
            name = match.group(1)
            if name not in template.placeholders:
                return match.group(0)  # never saved like this; shown as typed
            had_placeholder = True
            if name in template.blocks:
                block = template.blocks[name]
                items = values.get(name) or []
                return block.joiner.join(_render(store, block.template, item, drafts)
                                         for item in items)
            value = values.get(name)
            text = "" if value is None else html.escape(str(value), quote=False)
            # In a link's href="..." a quote would end the address.
            in_href = match.string[:match.start()].endswith('href="')
            return text.replace('"', "&quot;") if in_href else text

        rendered = PLACEHOLDER.sub(fill, line)
        if had_placeholder and _EMPTY_LINE.fullmatch(rendered):
            continue
        lines.append(rendered)
    return "\n".join(lines).strip()


def render(store: Store | None, template_id: str, values: dict[str, Any],
           severity: core.Severity | None = None,
           drafts: dict[str, str] | None = None) -> str:
    """Telegram HTML. `drafts` are unsaved texts by id, for previews and tests."""
    template = CATALOG[template_id]
    level = core.LEVEL.get(severity or template.severity, "")
    text = _render(store, template_id, {"level": level} | values, drafts)
    text = _PRE_EDGES.sub(lambda m: m.group(0).strip(), text)
    text = re.sub(r"\n?<(pre|blockquote(?: expandable)?)></(pre|blockquote)>", "", text)
    # A whole section left out leaves its blank lines on both sides: keep one.
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def plain(text: str) -> str:
    return html.unescape(re.sub(r"<[^>]+>", "", text))


@dataclass(frozen=True)
class Rendered:
    html: str
    title: str  # plain first line without the level, for the message log
    body: str


def message(store: Store | None, template_id: str, values: dict[str, Any],
            severity: core.Severity | None = None,
            drafts: dict[str, str] | None = None) -> Rendered:
    text = render(store, template_id, values, severity, drafts)
    first, _, rest = plain(text).partition("\n")
    level = core.LEVEL.get(severity or CATALOG[template_id].severity, "")
    title = first.strip()
    if level:
        title = title.removeprefix(f"{level} · ").removeprefix(level).strip()
    return Rendered(text, title[:200] or "(empty)", rest.strip())


# --- samples and checks -----------------------------------------------------------------


def sample_values(template_id: str) -> dict[str, Any]:
    return {name: sample for name, (_, sample) in CATALOG[template_id].placeholders.items()
            if name != "level"}


def sample(template_id: str, drafts: dict[str, str] | None = None,
           store: Store | None = None) -> Rendered:
    """The message as it would go out with sample values; a line template is
    shown inside its message."""
    template = CATALOG[template_id]
    target = template.parent or template_id
    return message(store, target, sample_values(target), CATALOG[target].severity, drafts)


def check(template_id: str, text: str) -> None:
    """Raise TemplateError for text that would not render as a valid message."""
    template = CATALOG[template_id]
    if not text.strip():
        raise TemplateError("The message cannot be empty.")
    if len(text) > MAX_TEXT:
        raise TemplateError(f"Keep it under {MAX_TEXT} characters.")
    unknown = sorted({m for m in PLACEHOLDER.findall(text) if m not in template.placeholders})
    if unknown:
        names = ", ".join("{" + n + "}" for n in unknown)
        raise TemplateError(f"Unknown placeholder: {names}.")
    for link in re.findall(r"<a\b[^>]*>", text):
        if not _TAG.fullmatch(link):
            raise TemplateError('A link needs its address from a placeholder: <a href="{url}">.')
    stack: list[str] = []
    for closing, tag, attr in _TAG.findall(text):
        wanted = {"blockquote": " expandable", "a": " href"}.get(tag)
        if tag not in TAGS or (attr and (closing or wanted is None
                                         or not attr.startswith(wanted))):
            raise TemplateError(f"<{tag}> is not allowed; use {', '.join(f'<{t}>' for t in TAGS)}.")
        if tag == "a" and not closing and not attr:
            raise TemplateError('A link needs its address from a placeholder: <a href="{url}">.')
        if not closing:
            stack.append(tag)
        elif not stack or stack.pop() != tag:
            raise TemplateError(f"</{tag}> does not close an open <{tag}>.")
    if stack:
        raise TemplateError(f"<{stack[-1]}> is never closed.")
    rendered = sample(template_id, {template_id: text}).html
    if _TAG_IN_PRE.search(rendered):
        raise TemplateError("Telegram allows no other tags inside <pre>.")
    if _BLOCK_IN_QUOTE.search(rendered):
        raise TemplateError("Telegram allows no <code>, <pre> or quote inside <blockquote>.")
    if len(rendered) > MAX_MESSAGE:
        raise TemplateError("With the sample values this is longer than Telegram allows.")
