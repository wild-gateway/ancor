# Ancor ⚓

🇮🇹 [Leggi in italiano](README.it.md) · 🌐 [wild-gateway.com/ancor](https://wild-gateway.com/ancor/)

**Anchor your files.** Free, open-source backups for Mac — made for people who work from home with a NAS and an external disk.

Ancor copies a folder (for example a shared folder on your NAS) to another disk, safely and with a friendly window. No Terminal, no subscriptions.

## Features

- **Multiple backups** — e.g. "NAS Archive → SSD" and "Photos → Disk 2", each with its own settings.
- **Safety trash** — files deleted or changed at the source are not lost: the old copy is moved to a `.ancor-trash` folder on the backup disk and kept for 30 days (you choose how long).
- **NAS recycle bin included** — files deleted by mistake on the NAS are saved too (you can turn it off).
- **Network shares** — Ancor connects your NAS share by itself when needed (password from the macOS Keychain).
- **Pause, resume, stop** — and it picks up where it left off next time.
- **Progress, history and notifications** — know when your last backup ran and how it went.
- **Built-in protection** — Ancor refuses to run if the source looks empty while the backup is full (e.g. a disconnected disk), and won't write to a disk that isn't plugged in.
- **English and Italian**, following your macOS language.

Your backup is a plain folder: you can open it from Finder on any Mac, no app needed.

## Install

1. Download **Ancor-1.0.0.dmg** from the [releases page](https://github.com/wild-gateway/ancor/releases).
2. Open it and drag **Ancor** into **Applications**.
3. Open Ancor from Applications or Spotlight.

The first time, if macOS says Ancor can't be opened because it comes from an unidentified developer, go to **System Settings → Privacy & Security**, scroll down and click **Open Anyway**. If a disk is blocked, Ancor shows you how to give it **Full Disk Access**.

To update, drag the new version into Applications and replace the old one: settings and history are kept.

## Requirements

- A Mac with Apple silicon (M1 or later). Intel Macs are not supported yet.
- macOS 13 or later. Everything else (Python, rsync) is included.

## For developers

```bash
git clone https://github.com/wild-gateway/ancor.git && cd ancor
bash scripts/install-dev.sh      # runs the app straight from the source folder
bash scripts/build-release.sh    # builds dist/Ancor-<version>.dmg
```

## How it works

Under the hood Ancor runs [rsync](https://rsync.samba.org) with safe options:

| Setting | What happens to a file deleted at the source |
|---|---|
| Safety trash (default) | moved to `.ancor-trash/<date>` on the backup, deleted after N days |
| Never remove | stays in the backup forever |
| Exact mirror | removed from the backup too |

Settings: `~/Library/Application Support/Ancor/` · Log: `~/Library/Logs/Ancor/ancor.log`

## Roadmap

- Releases signed and notarized by Apple
- Intel Mac build
- Scheduled backups and "start when the disk is plugged in"
- Menu bar icon
- Restore assistant

## License

MIT — see [LICENSE](LICENSE). Ancor comes with **no warranty**: always check your backups.

Ancor includes [rsync](https://rsync.samba.org), released under the GNU GPL v3; its license is bundled with the app and its source is available from the rsync website.

An open-source project by **Wild Gateway**.
