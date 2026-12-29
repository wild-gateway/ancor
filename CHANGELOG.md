# Changelog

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
