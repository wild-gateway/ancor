# Changelog

## 1.1.0 — automatic backups
- Scheduling: manual only, every day, chosen weekdays, every N hours within a time window, once a month (or the last day), when the destination disk is connected (at most once a day, or every time).
- Catch-up after the Mac was off or asleep, hourly retries until midnight when a disk is missing, "only on power adapter", eject the disk at the end.
- One background job (launchd) wakes the scheduler every 15 minutes, at login and when a disk is mounted. Backups run one at a time, the others wait in line.
- Backups run in a separate process: they keep going if the window is closed, and the window shows scheduled backups while they run.
- New window: statistics (last and next backup, last 30 days, space on destinations), a banner when something needs a look, one list with the running backup open in its row.
- New history: how each backup started, data copied, filters, problems explained in plain words, CSV export.
- Notifications are always sent when a backup fails or is skipped; success notifications are optional.
- When a scheduled backup is saved, Ancor checks right away that macOS lets it read and write the folders.
- Pause removed: Stop is enough, the next run copies only what's missing.
- Backups from 1.0 become "Manual only": nothing starts by itself until you choose a schedule.

## 1.0.0 — 2026-12-23 — first public release
- Multiple backups, each with its own source, destination and exclusions.
- Safety trash: files deleted or changed at the source are kept for N days (default 30).
- NAS recycle bin (#recycle, @Recycle) included by default, can be turned off.
- Automatic connection of network shares (password from the macOS Keychain).
- Pause, resume, stop; progress with speed and time left; history; macOS notifications.
- Protection against empty sources and disconnected disks.
- LED status lights, English and Italian.
- Help for macOS "Full Disk Access" when a disk is blocked.
- "Uninstall Ancor…" menu item (moves everything to the Trash, never touches backups).
- Distributed as a .dmg with rsync and Python included: no Terminal, no Homebrew.

Pre-release builds used internally were numbered 1.0.0–1.0.5.
