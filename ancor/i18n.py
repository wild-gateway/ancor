"""Tiny translation table: English and Italian."""

import os
import re
import subprocess

STRINGS = {
    "tagline": ("Anchor your files.", "Ancora i tuoi file al sicuro."),
    "backup": ("Backup", "Backup"),
    "new": ("New…", "Nuovo…"),
    "edit": ("Edit…", "Modifica…"),
    "delete": ("Delete", "Elimina"),
    "history": ("History", "Cronologia"),
    "source": ("Source", "Origine"),
    "destination": ("Destination", "Destinazione"),
    "available": ("available", "disponibile"),
    "not_available": ("not available", "non disponibile"),
    "not_connected": ("disk not connected", "disco non collegato"),
    "free": ("{size} free", "{size} liberi"),
    "connect": ("Connect", "Collega"),
    "eject": ("Eject", "Espelli"),
    "start": ("▶  Start backup", "▶  Avvia backup"),
    "pause": ("⏸  Pause", "⏸  Pausa"),
    "resume": ("▶  Resume", "▶  Riprendi"),
    "stop": ("■  Stop", "■  Ferma"),
    "ready": ("Ready.", "Pronto."),
    "comparing": ("Comparing folders… this can take a few minutes.",
                  "Confronto le cartelle… può richiedere qualche minuto."),
    "progress": ("{pct}%  ·  {speed}  ·  about {eta} left", "{pct}%  ·  {speed}  ·  mancano circa {eta}"),
    "last": ("Last backup: {when} — {result}", "Ultimo backup: {when} — {result}"),
    "never": ("Last backup: never", "Ultimo backup: mai"),
    "log": ("Log", "Registro"),
    "no_profiles": ("Create your first backup to get started: press “New…”.",
                    "Crea il tuo primo backup per iniziare: premi «Nuovo…»."),
    # results
    "res_ok": ("completed ✅", "completato ✅"),
    "res_vanished": ("completed ✅ (some files changed during the copy)",
                     "completato ✅ (alcuni file sono cambiati durante la copia)"),
    "res_partial": ("completed with errors ⚠️ — see the log", "completato con errori ⚠️ — guarda il registro"),
    "res_stopped": ("stopped by you ⏹", "interrotto da te ⏹"),
    "res_full": ("stopped: the destination disk is full ❌", "interrotto: il disco di destinazione è pieno ❌"),
    "res_error": ("error ❌ (code {code})", "errore ❌ (codice {code})"),
    # profile editor
    "title_new": ("New backup", "Nuovo backup"),
    "title_edit": ("Edit backup", "Modifica backup"),
    "name": ("Name", "Nome"),
    "name_hint": ("e.g. NAS Archive → SSD", "es. Archivio NAS → SSD"),
    "choose": ("Choose…", "Scegli…"),
    "share_url": ("Network share (optional)", "Cartella di rete (facoltativa)"),
    "share_hint": ("e.g. smb://192.168.1.10/Archive — Ancor connects it for you when needed.",
                   "es. smb://192.168.1.10/Archivio — Ancor la collega da sola quando serve."),
    "deleted_title": ("When a file is deleted or changed at the source",
                      "Quando un file viene cancellato o modificato nell'origine"),
    "del_safety_a": ("Move the old copy to Ancor's trash and keep it for",
                     "Sposta la vecchia copia nel cestino di Ancor e tienila per"),
    "del_safety_b": ("days", "giorni"),
    "del_keep": ("Never remove deleted files from the backup", "Non togliere mai dal backup i file cancellati"),
    "del_mirror": ("Exact mirror: remove them from the backup too", "Copia identica: toglili anche dal backup"),
    "excludes": ("Exclude (one pattern per line)", "Escludi (uno per riga)"),
    "excludes_hint": ("macOS and NAS system files (.DS_Store, @eaDir…) are always excluded automatically.",
                      "I file di sistema di macOS e del NAS (.DS_Store, @eaDir…) sono già esclusi in automatico."),
    "nas_trash": ("Include the NAS recycle bin (#recycle, @Recycle)", "Includi il cestino del NAS (#recycle, @Recycle)"),
    "nas_trash_hint": ("Recommended: keeps files deleted by mistake on the NAS, even if they were never backed up.",
                       "Consigliato: salva anche i file cancellati per errore sul NAS, pure quelli mai finiti in un backup."),
    "save": ("Save", "Salva"),
    "cancel": ("Cancel", "Annulla"),
    "err_name": ("Give this backup a name.", "Dai un nome a questo backup."),
    "err_paths": ("Choose both the source and the destination.", "Scegli sia l'origine sia la destinazione."),
    "err_overlap": ("Source and destination can't be the same folder or inside each other.",
                    "Origine e destinazione non possono essere la stessa cartella o una dentro l'altra."),
    "err_days": ("The number of days must be between 1 and 3650.", "I giorni devono essere tra 1 e 3650."),
    "mirror_warn": ("With an exact mirror, a file deleted by mistake at the source is also deleted from the "
                    "backup at the next run. Continue?",
                    "Con la copia identica, un file cancellato per errore nell'origine sparisce anche dal "
                    "backup al giro successivo. Continuare?"),
    # messages
    "src_missing": ("The source isn't available:\n{path}", "L'origine non è disponibile:\n{path}"),
    "dst_missing": ("The destination disk isn't connected:\n{path}",
                    "Il disco di destinazione non è collegato:\n{path}"),
    "src_empty": ("The source folder looks empty, while the backup has files in it.\n\nAncor stopped to "
                  "protect your backup. Check that the right disk or share is connected.",
                  "La cartella di origine sembra vuota, mentre il backup contiene dei file.\n\nAncor si è "
                  "fermato per proteggere il backup. Controlla che sia collegato il disco o la cartella giusta."),
    "rsync_missing": ("Ancor needs rsync 3.\n\nInstall it with Homebrew:\nbrew install rsync",
                      "Ancor ha bisogno di rsync 3.\n\nInstallalo con Homebrew:\nbrew install rsync"),
    "confirm_delete": ("Delete the backup “{name}”?\n\nOnly the settings are removed: your files and the "
                       "backup copy are not touched.",
                       "Eliminare il backup «{name}»?\n\nVengono tolte solo le impostazioni: i tuoi file e "
                       "la copia di backup non vengono toccati."),
    "confirm_quit": ("A backup is running. Stop it and quit?", "C'è un backup in corso. Fermarlo e uscire?"),
    "ask_eject": ("Backup completed.\nEject the destination disk?", "Backup completato.\nEspellere il disco di destinazione?"),
    "ejected": ("Disk ejected: you can unplug it now.", "Disco espulso: ora puoi staccarlo."),
    "eject_failed": ("Couldn't eject the disk: {err}", "Non riesco a espellere il disco: {err}"),
    "connecting": ("Connecting {url}…", "Collego {url}…"),
    "connected": ("Connected.", "Collegato."),
    "connect_failed": ("Couldn't connect. Open the share once from Finder (Cmd+K) and tick “Remember this "
                       "password in my keychain”.",
                       "Non riesco a collegarla. Aprila una volta dal Finder (Cmd+K) e spunta «Ricorda questa "
                       "password nel portachiavi»."),
    "paused": ("Paused. To unplug the disk, use Stop, not Pause.",
               "In pausa. Per staccare il disco usa «Ferma», non la pausa."),
    "fda_needed": ("macOS blocked Ancor from reading or writing some disks (“Operation not permitted”).\n\n"
                   "To fix it, add Ancor in System Settings → Privacy & Security → Full Disk Access, then "
                   "run the backup again.\n\nOpen that page now?",
                   "macOS ha impedito ad Ancor di leggere o scrivere su alcuni dischi («Operation not permitted»).\n\n"
                   "Per risolvere, aggiungi Ancor in Impostazioni di Sistema → Privacy e sicurezza → Accesso "
                   "completo al disco, poi rilancia il backup.\n\nAprire ora quella pagina?"),
    "paused_short": ("Paused", "In pausa"),
    "resumed": ("Resumed.", "Ripreso."),
    "stopping": ("Stopping…", "Mi fermo…"),
    "trash_cleaned": ("Ancor trash: removed {n} folder(s) older than {days} days.",
                      "Cestino di Ancor: eliminate {n} cartelle più vecchie di {days} giorni."),
    "run_start": ("=== Backup “{name}” started {when} ===", "=== Backup «{name}» avviato {when} ==="),
    "run_end": ("=== Backup {result} · {files} file(s) copied · {duration} ===",
                "=== Backup {result} · {files} file copiati · {duration} ==="),
    "notif": ("Backup “{name}” {result}", "Backup «{name}» {result}"),
    "history_title": ("History — {name}", "Cronologia — {name}"),
    "col_date": ("Date", "Data"),
    "col_result": ("Result", "Esito"),
    "col_duration": ("Duration", "Durata"),
    "col_files": ("Files", "File"),
    "history_empty": ("No backups yet.", "Ancora nessun backup."),
    "close": ("Close", "Chiudi"),
    "about": ("Ancor {version}\n\nAnchor your files.\nFree, open-source backups for Mac.\n\n"
              "An open-source project by Wild Gateway.",
              "Ancor {version}\n\nAncora i tuoi file al sicuro.\nBackup gratuiti e open source per Mac.\n\n"
              "Un progetto open source di Wild Gateway."),
    "menu_backup": ("Backup", "Backup"),
    "menu_language": ("Language", "Lingua"),
    "lang_auto": ("Same as macOS", "Come macOS"),
    "restart": ("Restart Ancor to apply the new language.", "Riavvia Ancor per applicare la nuova lingua."),
    "un_busy": ("Stop the running backup first.", "Prima ferma il backup in corso."),
    "un_menu": ("Uninstall Ancor…", "Disinstalla Ancor…"),
    "un_title": ("Uninstall Ancor", "Disinstalla Ancor"),
    "un_intro": ("Choose what to remove. Everything is moved to the Trash, so you can still change your mind.",
                 "Scegli cosa togliere. Tutto viene spostato nel Cestino, quindi puoi ancora ripensarci."),
    "un_app": ("The Ancor app", "L'app Ancor"),
    "un_settings": ("Settings and history", "Impostazioni e cronologia"),
    "un_logs": ("Log files", "File di registro"),
    "un_code": ("Source code folder (development version)", "Cartella del codice (versione di sviluppo)"),
    "un_code_warn": ("Tick the source code folder only if you don't have unsaved work in it.",
                     "Spunta la cartella del codice solo se lì dentro non hai modifiche tue da conservare."),
    "un_safe": ("Your files and your backups — including the .ancor-trash folder — are never touched.",
                "I tuoi file e i tuoi backup, compresa la cartella .ancor-trash, non vengono mai toccati."),
    "un_button": ("Move to Trash", "Sposta nel Cestino"),
    "un_confirm": ("Move {n} item(s) to the Trash and quit Ancor?", "Spostare {n} elementi nel Cestino e chiudere Ancor?"),
    "un_failed": ("These items couldn't be moved to the Trash, so they were left in place. "
                  "You can drag them to the Trash from Finder:\n\n{paths}",
                  "Questi elementi non sono stati spostati nel Cestino e sono rimasti al loro posto. "
                  "Puoi trascinarli nel Cestino dal Finder:\n\n{paths}"),
    "un_done": ("Ancor has been removed. Thanks for using it! ⚓", "Ancor è stato rimosso. Grazie per averlo usato! ⚓"),
    "open_log": ("Open log file", "Apri il file di registro"),
}

_lang = "en"


def system_language():
    try:
        out = subprocess.run(["defaults", "read", "-g", "AppleLanguages"],
                             capture_output=True, text=True, timeout=3).stdout
        m = re.search(r'"?([a-zA-Z]{2})[-_"\s]', out)
        if m:
            return m.group(1).lower()
    except (OSError, subprocess.SubprocessError):
        pass
    return (os.environ.get("LANG") or "en")[:2].lower()


def set_language(pref):
    global _lang
    code = system_language() if pref in (None, "", "auto") else pref
    _lang = "it" if code == "it" else "en"
    return _lang


def t(key, **kw):
    pair = STRINGS.get(key)
    if pair is None:
        return key
    text = pair[1] if _lang == "it" else pair[0]
    return text.format(**kw) if kw else text
