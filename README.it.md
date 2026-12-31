# Ancor ⚓

🇬🇧 [Read in English](README.md) · 🌐 [wild-gateway.com/ancor](https://wild-gateway.com/ancor/)

**Ancora i tuoi file.** Backup gratuiti e open source per Mac, pensati per chi lavora con un NAS e un disco esterno.

Ancor copia una cartella (per esempio una cartella condivisa del tuo NAS) su un altro disco, in modo sicuro e con una finestra semplice. Niente Terminale, niente abbonamenti.

È lo strumento della guida [Il data server di casa](https://wild-gateway.com/guide/backup/), e mette in pratica le tappe 1, 2 e 3.

## Cosa fa

- **Più backup**, per esempio "Archivio NAS → SSD" e "Foto → Disco 2", ognuno con le sue impostazioni.
- **Cestino di sicurezza.** I file cancellati o modificati all'origine non vanno persi. La copia vecchia finisce nella cartella `.ancor-trash` sul disco di backup e resta lì per 30 giorni, o per quanto decidi tu.
- **Cestino del NAS incluso.** Vengono salvati anche i file cancellati per errore sul NAS, e puoi disattivarlo.
- **Cartelle di rete.** Ancor collega da solo la cartella del NAS quando serve, con la password presa dal Portachiavi di macOS.
- **Backup automatici** ogni giorno, nei giorni che scegli, ogni tot ore, una volta al mese o appena colleghi il disco. Se il Mac era in stop recupera al risveglio. Se il disco manca riprova ogni ora e ti avvisa.
- **Ancor non deve restare aperto.** I backup pianificati li fa partire macOS, anche dopo un riavvio.
- **Ferma quando vuoi.** Al giro successivo copia solo quello che manca.
- **Statistiche, cronologia e notifiche.** Ultimo e prossimo backup, gli ultimi 30 giorni a colpo d'occhio, lo spazio rimasto su ogni disco e una notifica ogni volta che un backup non riesce o salta.
- **Protezioni integrate.** Ancor non parte se l'origine sembra vuota mentre il backup è pieno, per esempio con un disco scollegato, e non scrive su un disco che non è collegato.
- **Italiano e inglese**, secondo la lingua del Mac.

Il backup è una normale cartella, che apri dal Finder su qualunque Mac anche senza Ancor.

## Installazione

1. Scarica **Ancor-1.1.0.dmg** dalla [pagina delle release](https://github.com/wild-gateway/ancor/releases).
2. Aprilo e trascina **Ancor** nella cartella **Applicazioni**.
3. Apri Ancor da Applicazioni o da Spotlight.

Ancor non ha ancora la firma di Apple per gli sviluppatori. La prima volta macOS potrebbe dire che non può aprirla perché lo sviluppatore non è verificato. In quel caso apri **Impostazioni di Sistema › Privacy e sicurezza**, scorri in fondo e premi **Apri comunque**. Se un disco risulta bloccato, Ancor ti spiega come dargli l'**Accesso completo al disco**.

Per aggiornare, trascina la nuova versione in Applicazioni e sostituisci la vecchia. Impostazioni e cronologia restano.

## Requisiti

- Un Mac con chip Apple (M1 o successivi). I Mac con processore Intel non sono ancora supportati.
- macOS 13 o successivo. Tutto il resto (Python e rsync) è incluso.

## Licenza

MIT, vedi [LICENSE](LICENSE). Ancor è fornito **senza garanzia**, quindi controlla sempre i tuoi backup.

Ancor include [rsync](https://rsync.samba.org), distribuito con licenza GNU GPL v3. La sua licenza è inclusa nell'app e il codice sorgente è disponibile sul sito di rsync.

Un progetto open source di **Wild Gateway**.
