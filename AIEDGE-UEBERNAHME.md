# Übernahmekandidaten aus AIEdge / jomjol

Stand: 29.11.2026 · Ziel: comdataFork (`main`, v18-Linie)

Ankreuzen mit `[x]`. Aufwand: **S** ≤ halber Tag · **M** 1–3 Tage · **L** 1–2 Wochen · **XL** Architektur / neues Modell.

**Grundregel (29.11.2026):** Die Home-Assistant-REST-API bleibt der **primäre** Kommunikationsweg des Geräts.
MQTT, Domoticz, Webhook, InfluxDB, Prometheus und eine Companion-App sind Zusatzwege und nie die Quelle der
Wahrheit. Für die markierten Punkte heißt das konkret:

- **A7** — Snapshot-Inhalt ja, aber über einen REST-Endpunkt, den die HA-Integration pollt; das MQTT-Topic bleibt
  optional und standardmäßig aus.
- **E1** — Companion berechnet höchstens Diagramme/Backups; Ablesung und Veröffentlichung bleiben auf dem Gerät und
  gehen über die HA-API. Kein Umbau zu „Server rechnet, Gerät liefert nur Bilder".
- **F2** — Domoticz ist ein zusätzlicher Consumer desselben Datenpfads, kein zweiter primärer Weg.
- **E6** — entfällt (nicht markiert); HA-Sensoren entstehen in der bestehenden Integration aus `/process_data`.

Markiert am 29.11.2026: alles außer **C4** (History-Einheitenumschaltung) und **E6** (Tages-/Gas-Sensoren).

## Umsetzungsstand 29.11.2026 (erster Increment)

Verifiziert am Gerät (10.0.1.20): Build `pio run -e esp32cam` erfolgreich (mit `-j 1`, weil parallele
tflite-Kompilierung den Container per OOM killt), Paket
`AI-on-the-edge-device__esp32cam__comdataFork_261129-202815.zip` per `POST /ota/<zip>` installiert,
`firmware_version` und `html_version` beide `main-38b9c6c+`.

- `GET /cycle_timing` liefert nach vier Zyklen: `attempts 4`, `completed 4`, `missed 0`,
  `capture.interval_ms 59977`, `duration_ms ~17000`, `accepted true`, Stufenzeiten getrennt.
- `503`-Verhalten belegt: ein `/camera?task=capture` während einer laufenden Aufnahme antwortet
  `HTTP/1.1 503 Service Unavailable` mit `Retry-After: 5`; außerhalb der Aufnahme `200`.

**Neu in diesem Branch**

- **B1 + A9** — `CycleTelemetry.h` mit Boot-Identität, Ringpuffer der letzten acht Zyklen, Zählern (Versuche, abgeschlossen, fehlgeschlagen,
  >30 s, verpasste Slots), Stufenzeiten und Aufnahmeintervall; neuer REST-Endpunkt `GET /cycle_timing`
  (Doku: `docs/API/REST/cycle_timing.md`). Der Scheduler hält jetzt monotone Startslots (`CycleSchedule.h`,
  reine Ganzzahllogik): ein 35-s-Zyklus bei 30-s-Intervall überspringt den 30-s-Slot und startet um 60 s,
  statt direkt hintereinander zu laufen; ein manueller `/cycle_start` verankert neu. Aufnahmezeitpunkt kommt
  aus `captureToBasisImage`. Die Slot-Arithmetik hat einen Host-Test
  (`code/test/host/test_cycle_schedule.py`, 24 Prüfungen), der mit dem echten Header kompiliert und läuft.
- **A3 (Cross-Dial, nur Meldung)** — `DialConsistency.h` prüft den Zehnerübertrag benachbarter analoger Wähler
  (Toleranz 1,1 Wählereinheiten, Umbruch an der Nullmarke) und meldet Abweichungen im Log (einmal pro Boot auf
  WARN, danach DEBUG) sowie als `dial_mismatches` in `/cycle_timing`. Host-Test
  `code/test/host/test_dial_consistency.py`. **Befund am Gerät:** `main_ana1=0.7`, `ana2=7.9`, `ana3=9.2` passen
  zusammen, `ana4=5.0` liegt stabil 3,0 Einheiten neben dem erwarteten 2,0 – entweder ein anderer Maßstab des
  feinsten Wählers, eine hängende Nadel oder ein Modell-Bias; die Ablesung selbst bleibt unverändert.
- **A2 (Sichtbarkeit, nur Meldung)** — `RoiVisibility.h` prüft jeden analogen Wähler-Ausschnitt auf Kontrast
  (Luma-Mittel, Streuung, Anteil fast schwarzer/weißer Pixel) und meldet „flat / too dark / too bright" im Log
  samt ROI-Name; gezählt als `visibility_warnings` in `/cycle_timing` und auf der Diagnose-Seite. Bewusst **ohne**
  Ablehnung der Ablesung – der Zähler läuft produktiv. Host-Test `code/test/host/test_roi_visibility.py` belegt
  die Erkennung (uniform/schwarz/weiß/strukturiert), am Gerät bleibt der Zähler nach mehreren Zyklen bei 0.
- **Stall-Aufsicht** — ein kleiner Supervisor-Task startet das Gerät neu, wenn bei aktivem Autostart 20 Minuten
  lang kein Zyklus abgeschlossen wurde (hängender Kamera-/Treiberpfad). Setup-Modus, manueller Betrieb und der
  Start vor dem ersten Zyklus sind ausgenommen; im Normalbetrieb greift er nie ein (am Gerät geprüft: kein
  Eintrag, Health-Gate grün). Der Auslösepfad selbst ist ohne künstlich herbeigeführten Hänger nicht geprüft.
- **B2** — HTTP-Kamerazugriffe (`/camera?task=capture`, `?task=stream`, Dateiaufnahme) warten nur noch 500 ms auf
  den Kamera-Mutex und antworten dann `503` mit `Retry-After: 5` statt den Webserver für einen ganzen Zyklus zu
  blockieren. Der Erkennungspfad wartet weiter unbegrenzt.
- **C2 (Cycle-Diagnose)** — neue WebUI-Seite `sys_cycle_timing.html` unter *System → Cycle Timing*: Zähler,
  letzter Zyklus, die letzten acht abgeschlossenen Zyklen (Dauer, Aufnahmeintervall, Ergebnis), Phasenzeiten,
  Boot-ID, optionaler Auto-Refresh; deutsche Beschriftung über `i18n.de.js`.
  Lokal mit Stub-Endpunkt in Chrome gerendert und geprüft, danach per `/upload/html/…` direkt aufs Gerät gelegt.
- **B1-Werkzeug** — `tools/cycle_trial.py` sammelt `/cycle_timing`-Proben (Login, Boot-ID-Prüfung, Median/Min/Max
  für Zyklusdauer und Aufnahmeintervall) und meldet eine unsaubere Kadenz mit Exitcode 1. Am Gerät gelaufen:
  8 Proben über 80 s, 1 Zyklus, 0 Fehler, Intervall-Median 60013 ms.
- **Deployment-Prüfung** — `tools/device_check.py` prüft nach jedem Deploy Firmware-/HTML-Gleichstand, Update-Zustand,
  kein Restpaket, Heap, Boot-ID, Zykluszähler und die Diagnose-Seite (10 Prüfungen, Exitcode 1 bei Abweichung);
  am Gerät gelaufen und mit absichtlich falscher `--expect-version` als Fehlerfall belegt.
- **B6-Grundlage im UI** — die OTA-Seite hat eine Karte „Gerätezustand nach dem letzten Start" (Abbild-Zustand,
  Neustart-Grund, Laufzeit, freier Heap, bereitliegendes Paket) aus `/ota_health`; lokal mit Stub gerendert und
  auf dem Gerät ausgeliefert.
- **B6-Grundlage** — `GET /ota_health` meldet zusätzlich `html_version` und `version_match`; die OTA-Seite warnt,
  wenn Firmware und WebUI auseinanderlaufen (das Fehlerbild „neue Firmware, alte Oberfläche"). Beide Zweige am
  Gerät belegt: normal `true`, nach dem Schreiben einer abweichenden `/html/version.txt` `false`, nach dem
  Zurückschreiben wieder `true`. Dazu ein Health-Gate `update_healthy`: Versionen gleich, mindestens ein
  vollständiger Zyklus gelaufen und der letzte Start kein Panic/Watchdog/Brownout – am Gerät beide Zweige
  belegt (manipulierte Version → `false`, zurückgesetzt → `true`). Und `GET /ota_health` liefert schreibfrei, was läuft und wie der letzte Start endete:
  Firmware-Version, laufende Partition, `image_state`, `reset_reason`, Uptime, freier Heap, ob ein Staging-Paket
  wartet und welche HTML-Version darin steckt. Damit ist ein Deployment nachprüfbar (Doku: `docs/API/REST/ota.md`).
- **B5** — OTA prüft vor dem Schreiben (und, wenn die Asset-Größe bekannt ist, vor dem Download) den freien
  SD-Platz: Paket × 2 + 1 MiB Reserve. Fehlt Platz, bricht der Pull mit `insufficient SD space (… free, … required)`
  ab, statt halb zu schreiben. Seit 30.11. gilt die Prüfung auch für den Upload-Pfad `POST /ota/<zip>`
  (`507 Insufficient Storage`, bevor das erste Byte geschrieben wird).
- **B8 (Teil)** — Datenlog-Zeile wird zusätzlich `fflush`/`fsync`-gesichert, damit ein Stromausfall keine halbe
  Zeile hinterlässt.

**Bereits vorhanden, kein Port nötig** (gegen den Code geprüft)

- **B3** — `writeConfigFile()` schreibt mit `fflush`/`fsync`, hält eine Fallback-Kopie und `readConfigFile()`
  fällt bei defekter Datei auf Fallback bzw. Default zurück (`configClass.cpp:85,1294`).
- **F1** — MJPEG-Stream existiert als `/camera?task=stream` und `…&task=stream_flashlight`.
- **F3** — Der Analog-ROI-Editor zeichnet bereits vom Zentrum (`mouseMove()` in `edit_sequence.html` nutzt
  `rect.centerX/centerY`), es gibt nur keinen Schalter dafür.
- **D3 (Kern)** — Der Stream gibt den Kamera-Mutex vor dem Netzversand frei; offen bleibt der eigene 1-MiB-PSRAM-Puffer.
- **C3 (Teil)** — `GET /wlan?task=scan` und `getWlanNetworks()` existieren, aktuell nur in der Konfigurationsseite
  verdrahtet, nicht im Setup-Assistenten.
- **B7** — Wiederaufnahme nach unterbrochenem Update ist im Fork bereits eingebaut: `checkOtaUpdate()` läuft bei
  jedem Boot (`code/main/main.cpp:120`), findet ein liegengebliebenes `/ota_staged/ota_package`, räumt Reste weg,
  entpackt erneut, validiert und flasht; ein 5-Minuten-Watchdog und Fehlerpfade löschen den Staging-Ordner, statt
  in eine Schleife zu laufen (`server_ota.cpp:535-670`). Stromausfall während des Flashs lässt die alte App
  bootbar, das Paket bleibt liegen und wird beim nächsten Boot erneut verarbeitet.

**Offen** (Reihenfolge wie oben, Aufwand unverändert): B4, B6, C1, D2, E1–E5. (A1, A4, A5, A6, A8 sind nach Prüfung nicht übertragbar bzw. abgedeckt; A2 und A3 sind als reine Meldungen umgesetzt.)

### Nicht übertragbar bzw. bereits abgedeckt (gegen den Code geprüft)

- **A4/A5 (Accounting, Checkpoints)** — unser Zähler liefert einen **absoluten** Wert aus Ziffern plus Analogwählern;
  die Umdrehungszählung zwischen zwei Bildern, die AIEdges Engine nötig macht, entfällt hier. Sprünge begrenzt
  `postprocessing.sequence[].maxRate` (Rate pro Minute, `cfgDataStruct.h:173`), Mehrdeutigkeit fängt der
  Rate-Guard mit Fallback. Der Zustand liegt bereits in NVS (Fallback-Wert + Zeitstempel, jede Runde
  geschrieben); ein zweiter Checkpoint-Store würde dieselbe Information doppelt führen.
- **A6 (Max-Durchfluss)** — inhaltlich dasselbe wie `maxRate`; ein separater Grenzwert ohne neue Information.
- **A8 (Meter-Profil)** — Zählertyp/Einheit (`homeassistant.metertype`), `decimalshift` je Sequenz und
  kameraunabhängiger Start existieren; die HA-Integration bildet die Einheiten ab. Eine zusätzliche
  Profil-Abstraktion ändert daran nichts.
- **A1 (Polar-Reader)** — braucht ein auf diesen Zähler trainiertes Modell. Die vorhandenen Ziffern-/Analog-CNNs
  liefern am Gerät stabile Werte (453,07 über viele Zyklen), der Umbau wäre ein Projekt ohne belegten Nutzen.

### B4 (Storage-Recovery): Stand

Die Recovery-Seite `GET /recovery` ist gebaut und am Gerät geprüft: sie liest nichts von der SD-Karte und zeigt
Firmware-/WebUI-Version, Kartenstatus samt freiem Speicher (am Gerät: „mounted, 3743 MB free of 3772 MB"),
Neustart-Grund, Laufzeit, freien Heap und Hinweise; ohne Login antwortet sie 401 wie der Rest der WebUI. Sie
ist vor den Wildcard-Routen registriert, sonst schluckt der Datei-Handler sie. Offen bleibt der Start ohne
SD-Karte: dafür braucht es einen eigenen HTTP-Server plus Netzwerk-Start vor der SD-Prüfung. Im Boot-Pfad ist
inzwischen eingebaut: drei schnelle Mount-Versuche, danach alle 10 s ein weiterer; nach zwei Minuten ohne
Karte startet das Gerät neu (setzt den SDMMC-Host zurück) statt stehenzubleiben. Eine Notfall-UI ohne Karte
braucht einen eigenen HTTP-Server plus Netzwerk-Start vor der SD-Prüfung; ohne physischen Zugang zum Gerät
(SD ziehen) ist das nicht überprüfbar und bleibt offen.

### Zurückgestellt, mit Begründung

- **D1 (RGBW)** — die vendorte `roboticsbrno__smartleds`-Komponente
  (`code/managed_components_mod/roboticsbrno__smartleds/src/SmartLeds.h:50-58`) kennt nur drei Byte pro Pixel;
  RGBW verlangt einen Patch an der Bibliothek (TimingParams, Rgb-Struct, Encoder). An diesem Gerät hängt kein
  RGBW-Streifen, eine Änderung wäre also weder prüfbar noch nützlich. Aufwand bleibt S/M, sobald Hardware da ist.
- **F2 (Domoticz)** — kein Domoticz im Einsatz, und nach der Grundregel ist MQTT nur Zusatzweg. Wird erst
  gebaut, wenn ein Broker/Consumer dafür existiert.
- **C3 (WLAN-Scan im Setup)** — `setup.html` hat gar keinen WLAN-Schritt; SSID/Zugangsdaten kommen aus
  `wlan.ini`/NVS bzw. dem AP-Modus. Der Scan (`GET /wlan?task=scan`, `getWlanNetworks()`) ist in der
  Konfigurationsseite bereits verdrahtet. Nur ein Umbau des Setup-Assistenten würde hier etwas ändern.
C4 und E6 sind nicht markiert und bleiben außen vor.

## Befund am Gerät während der Verifikation (nicht von diesem Branch verursacht)

- Rohwert stabil `453.06892`, Fallback `457.945630`, Status `E92 Rate too high (<)`, Rate −4.96 m³/min.
  Das Referenzbild (`/img_tmp/alg_roi.jpg`) zeigt eindeutig `0 0 4 5 3` – der Rohwert stimmt, der gespeicherte
  Fallback liegt 4.9 m³ zu hoch, weshalb jeder neue Wert verworfen wird. Der Zustand bestand schon vor dem
  Deploy (Log 21:28/21:29). Bereinigen nur mit `GET /set_fallbackvalue?sequence=main&value=-1` (Fallback
  löschen), damit der nächste plausible Wert übernommen wird – das ändert den Zählerstand in Home Assistant
  und ist deshalb eine Entscheidung des Nutzers. `tools/fallback_check.py` zeigt die Abweichung an und
  leert den Fallback nur mit ausdrücklichem `--clear` (am Gerät geprüft: Rohwert 453.07189, veröffentlicht
  457.94563, Exitcode 2).
- Einzelner Ausreißer `157.06783` um 21:32 (Rate −291) – bekannter Digit-Fehlgriff, vom Rate-Limiter korrekt
  verworfen.
- Das Gerätedatum ist korrekt (`current_time 2026-11-29T21:34+0100`); `data_2025-11-26.csv` ist ein Altbestand,
  Datenlogging ist derzeit aus.



## Prüfumfang

- AIEdge `codex/aiedge-publication` (HEAD 25.09.2026), Merge-Base mit jomjol `main` = `a1ccda2` (v16.1.0, 11.01.2026).
  Diff: 497 Dateien, +38.135/−7.218 Zeilen (96 geändert, 392 neu, 9 gelöscht).
- Das Repo hat 142 `codex/*`-Branches; der jüngste (`aiedge-backup-pacing-dev160`, 28.11.2026) ist ein Superset des
  publication branch (+310 Commits, +58.311 Zeilen, u. a. `aiedge_app/`). Gruppe E ist dieser dev-Linie zugeordnet.
- Gegenprobe gegen unseren `main`: Demo-Modus, CSV-Export, gal/min, OV3660/OV5640, gzip, MQTT/Influx/Webhook/
  OpenMetrics, `/metrics` sind vorhanden und stehen deshalb nicht auf der Liste.
- Gelesen: Code und Doku. Nicht gebaut, nicht geflasht. Aufwände sind Portieraufwand in die v18-Struktur,
  kein Cherry-Pick: AIEdge sitzt auf jomjol v16 (`config.ini`, `jomjol_*`-Komponenten, andere Flow-Klassen).
  Gut übertragbar sind die eigenständigen Header (`MeterAccounting.h`, `CycleSchedule.h`, `MeterCheckpoint.h`,
  `ConfigJournal.h`).

## A · Erkennung & Abrechnung (AIEdge, publication)

- [X] **A1 Polar-Reader (PolarV1)** — opt-in-Ablesepfad: Marker-Registrierung, Perspektiv-Warp, eingefrorenes
  int8-Modell mit SHA-Prüfung, Sichtbarkeits-Ablehnung, Ausgabe erst wenn alle sechs Wähler bestehen.
  `code/components/jomjol_flowcontroll/ClassFlowCNNPolar.cpp`, `jomjol_tfliteclass/Polar{Pipeline,Warp,Calibration,ModelRoles}.h`.
  Modell ist auf deren Gaszähler trainiert. · **XL**
- [X] **A2 Sichtbarkeitsprüfung** — Kontrast- und „Zeiger im Feld"-Check vor der Inferenz; verdeckte Zeiger werden
  verworfen. `PolarVisibility.h` (62 Z., 108 Crop-Fixtures, 0 abweichende Bytes). Schwellen neu kalibrieren. · **M**
- [X] **A3 Cross-Dial-Konsistenz** — benachbarte Zeiger müssen im 0.11-Wähler-Band zusammenpassen, sonst Ablehnung
  statt Veröffentlichung. Reine Rechenlogik, unabhängig vom Polar-Modell. · **M**
- [X] **A4 Meter-Accounting** — Kandidatenintervalle aus Nebenradposition × Umdrehungszahl, geschnitten mit
  Hauptregister-Delta, Nichtnegativität und optionalem Maximaldurchfluss; mehrdeutig → `null`.
  `MeterAccounting.h` (139 Z.), Python-Referenz, 2.500 differentielle Tests. Einheiten hart auf ft³
  (5 ft³/Umdrehung, 100 ft³/Schritt) → für uns zu generalisieren. · **L**
- [X] **A5 Segmente & Checkpoints** — dauerhafte abgeschlossene Segmente, 229-Byte-Checkpoint mit Modell-/Kalibrier-Hash
  und CRC32, asynchroner Scan über `POST /meter_history`.
  `MeterCheckpoint.h`, `MeterHistory*.h`, `MeterCumulative.h`. · **M**
- [X] **A6 Max-Durchfluss-Option** — Config-Feld (ft³/h) löst mehrdeutige Umdrehungszahlen auf; „gespeichert, aber
  nicht aktiv" wird getrennt gemeldet. · **S**
- [X] **A7 MQTT-Accounting-Snapshot** — opt-in `…/accounting/status`, `retain=false`, explizite ft³-Felder,
  keine Änderung an Alt-Topics (`PublishAccountingStatus`). · **S**
- [X] **A8 Meter-Profil & Einheiten** — Zählertyp/Skalen als Profil, kamera-unabhängiger Start, Umrechnung auch der
  gespeicherten Historie; `GET/POST /meter_profile`, `/meter_assumptions`.
  `MeterProfile*.h`, `MeterDisplay.h`, `MeterAssumptions.h`. · **M**
- [X] **A9 Aufnahme-Zeitstempel & Boot-ID** — Treiber-Zeitstempel des ersten DMA-Puffers wandert ins Bild,
  128-Bit-Boot-Identität; Intervalle über Reboots werden nicht verglichen.
  `CycleTelemetry.h`, `TelemetryBootIdentity.h`. · **S**

Nicht angekreuzt, nur Werkzeuge ihrer Validierung: `PolarFullFrameTest`, `polar_jpeg_test`, `MeterRecovery.h`,
`ReadingFormat`.

## B · OTA & Betriebsrobustheit (AIEdge)

- [X] **B1 Zyklus-Telemetrie & Slot-Scheduling** — `GET /cycle_timing` mit Versuchen/Fehlschlägen/Überlappungen,
  Stufenzeiten, verpassten Slots, Aufnahmeintervallen; Scheduler hält monotone Startslots, holt Überläufe nicht nach.
  `CycleTelemetry.h`, `CycleSchedule.h` (24 Z., 10.015 Referenzfälle). Unser Loop nutzt ein einfaches Intervall. · **S/M**
- [X] **B2 Busy-Handling** — Kamera-/Processing-Mutex mit 503 + `Retry-After`, Aufnahme-Admission; voller Zyklus-Guard
  lässt parallele Aufrufe sofort scheitern. Wir haben einen Kamera-Mutex, aber keine 503-Antworten. · **S**
- [X] **B3 Config-Journal** — zweiphasig: Journal mit Alt/Neu + CRC, fsync, Readback, Recovery vor dem Parsen;
  unklarer Zustand → „storage unsafe", kein Erkennen. `ConfigJournal.h`, `FileConfigStorage.h`. · **M**
- [X] **B4 Storage-Recovery-Server** — firmware-eigene Notfall-UI samt gespeicherter WLAN-Daten, wenn SD fehlt/kaputt
  (`/recovery/status`, `/sysinfo`, `/info`). `StorageRecovery.cpp`, `RecoveryWifi.h`. · **L**
- [X] **B5 SD-Platzprüfung vor OTA** — benötigte Bytes (ZIP + entpackt + Reserve) gegen freie FAT-Cluster, mit Retry,
  ohne Nutzerdateien zu löschen. · **S**
- [X] **B6 Managed-Bundle-OTA** — versioniertes Bundle, per-App-Asset-Index, SHA-Abgleich mit der geflashten Partition,
  Boot-Slot-Wahl, Health-Gate nach dem Boot, Schreibschutz für den Bundle-Namespace
  (`/bundle_stage`, `/bundle_install`, `/bundle_status`). `DeviceBundleManifest.h`, `StageDeviceBundle.h`,
  `InstallBundleIndex.h`, `BootBundle.h`, `OtaHealthPolicy.h`. Überschneidet sich mit unserem gestagten OTA,
  bringt aber Modell/Assets und Health-Gate. · **L**
- [X] **B7 Update-Recovery** — unterbrochenes Staging und unterbrochene Index-Veröffentlichung werden beim nächsten
  Boot fortgesetzt, angefangene Dateien bleiben erhalten. `PendingBundleRecovery.h`. · **M**
- [X] **B8 Strikte Zeitstempel & transaktionales Laden** — gespeicherte Ablesungen: Kalender-/Leap-Year-Prüfung,
  UTC-Offset, Zukunft ist nicht frisch; eine kaputte Zeile lädt keinen halben Satz mehr.
  `SavedReadingTime.h`, `DataTail.h`, Row-Loader in `server_help.cpp`. Bestes Aufwand/Nutzen-Verhältnis. · **S/M**

## C · WebUI & Zugang (AIEdge)

- [X] **C1 NVS-Passwort & USB-Reset** — geräteweites Passwort (PBKDF2-HMAC-SHA256, 20.000 Iterationen, 16-Byte-Salt)
  im NVS, unabhängig von der SD; Ersteinrichtung per Setup-Code über USB-Seriell; Reset nur über
  `AIEdge AUTH RESET` + Bestätigungscode. `WebsiteCredentialStore.cpp`, `WebsiteHttp.h`, `shared/WebsitePasswordPage.h`.
  Unser Formular-Login mit Sessions bleibt; interessant sind NVS-Speicherung und USB-Reset. · **M**
- [X] **C2 Diagnose-Seiten** — `recognition.html`, `meter_diagnostics.html`, `data-hub`, `settings-hub`, `system-hub`,
  `logs-ui.js`, `camera-hub.html` mit Live-Vorschau. Einzeln übernehmbar. · **S je Seite**
- [X] **C3 WLAN-Scan im Setup** — Netzliste, Rescan, manuelle Eingabe im Setup (`wifi-ui.js`, `setup-ui.js`). · **M**
- [ ] **C4 History-Einheitenumschaltung** — gespeicherte Historie in anderer Einheit anzeigen, kanonischer Wert
  unverändert, ohne Neustart getestet. `MeterDisplay*`, `history-ui.js`. · **M**

## D · Licht & Bildpfad (AIEdge)

- [X] **D1 RGBW-Beleuchtung** — `LEDType = SK6812_RGBW` mit vier Byte GRBW, `LEDColor = R G B [W]`, gemeinsame
  Master-Intensität aus der Kamera-PWM, internes PWM statt `gpio_set_level`.
  `LightChannels.h`, `RmtDriver5.cpp`. Nur nötig, wenn ein RGBW-Streifen verbaut wird. · **S/M**
- [X] **D2 Remote-Bildarchiv** — Spool-Queue (8 Einträge / 8 MiB), HTTPS-Upload mit Timeout/Backoff, Empfänger mit
  `POST /v1/captures`, Receipts, Status-Endpoint, Docker-Empfänger, Audit-/Galerie-Tools.
  `ImageArchive*.h/cpp` (17 Dateien), `tools/image-archive/`. · **L**
- [X] **D3 Async-Stream-Worker** — ein Worker, Kamera wird vor dem Netzversand freigegeben, JPEG-Puffer auf 1 MiB
  PSRAM begrenzt, Fehler brechen sauber ab. `StreamPreview.h`, `LIGHTING-PORT-STATUS.md`. · **M**

## E · Neue Companion-Linie (nur dev-Branches, Stand 28.11.2026)

Nicht im publication branch; liegt in `codex/aiedge-*-dev1xx`.

- [X] **E1 HA-App statt Geräte-Rechenlast** — `aiedge_app/`: Python-Dienst/HA-Add-on (`config.yaml`, `Dockerfile`,
  `repository.yaml`), holt Bilder über ein eigenes Kamera-Protokoll, macht Alignment, Polar-Erkennung, Kalibrierung
  (drei Marker, Vorschläge), Review, Accounting und MQTT auf dem Server. Gerät müsste nur Bild + Licht liefern. · **XL**
- [X] **E2 Dashboard & Charts** — native Übersicht, Stunden-/Tages-/Lücken-Diagramme, Chart-Cache, mobile Charts,
  Lücken getrennt vom Verbrauch. · **L**
- [X] **E3 Foto-Retention & Hot-Backup** — Aufbewahrungsregeln, Backup ohne Aufnahmepause (`hot_backup.py`,
  `image_retention.py`), optionale SMB/NFS-Kopie. · **M/L**
- [X] **E4 Capture-Deadlines** — geplante Wähleraufnahmen bei langsamer Kamera priorisieren (`dev155`), dazu
  `capture_admission` (`dev156`), `busy_gap`/`busy_meter_recovery`. · **M**
- [X] **E5 Ereignis-Modus** — nur die letzten zwei Wähler erkennen, Rückfall auf volle Erkennung (`dev29`). · **M**
- [ ] **E6 Tages-/Gas-Sensoren** — Tagesverbrauch, Stundensummen, Gas-Trends als HA-Sensoren
  (`ha_gas_sensors.py`, `daily_mqtt.py`). · **M**

## F · jomjol (v16.1), das bei uns fehlt

- [X] **F1 MJPEG-Stream** — jomjol hat seit 15.2 `GET /stream`; wir nur `GET /camera` (Einzelbild). AIEdge hat ihn um
  den Async-Worker (D3) umgebaut. · **M**
- [X] **F2 Domoticz-MQTT** — eigenes Discovery-/Publish-Schema für Domoticz. Bei uns nicht vorhanden. · **S**
- [X] **F3 „Draw from center"** — Checkbox im Analog-ROI-Editor, Zeiger werden vom Zentrum aus gezeichnet
  (`sd-card/html/edit_analog.html:159`). · **S**

## Kleinkram (Sekunden bis Minuten, keine eigene Zeile nötig)

- `default_entity_id` im HA-Discovery-Payload (jomjol 16.1)
- `ChangeRateThreshold = 0` zulassen (jomjol 16.1)
- aktualisierte SD-Karten-Herstellerliste
- `duration`-Device-Class für Uptime

## Vorschlag Reihenfolge

1. B8, B3, B1, B2 — klein, wirken sofort auf Datenqualität und Diagnose.
2. A9, A6, A7, A3 — Abrechnung/Plausibilität ohne Modellwechsel.
3. B5, B7, C2, F3 — kleine Robustheits- und UI-Posten.
4. Erst danach A1/A4/E1 — die großen Würfe mit eigenem Modell bzw. neuer Architektur.

## Quellen im Detail

- AIEdge-Diff: `git diff --name-status a1ccda2 HEAD` im AIEdge-Clone.
- Selbsttragende Kandidaten zum direkten Portieren: `MeterAccounting.h`, `MeterCheckpoint.h`, `CycleSchedule.h`,
  `CycleTelemetry.h`, `ConfigJournal.h`, `SavedReadingTime.h`, `PolarVisibility.h`.
- Doku mit Evidenz: `docs/STATUS.md`, `docs/DEPLOYED-IMPROVEMENTS.md`, `POLAR-PORT-STATUS.md`,
  `METER-ACCOUNTING.md`, `OTA-STATUS.md`, `REMOTE-IMAGE-STORAGE.md`, `docs/WEBSITE-AUTHENTICATION.md`,
  `CONFIG-SAVE-STATUS.md`, `CYCLE-TIMING.md`, `LIGHTING-PORT-STATUS.md`.

## Vorfall 30.11.2026: Gerät nach OTA-Test nicht erreichbar

Versuch, die Firmware-Hash-Prüfung aus einem `manifest.json` im OTA-Paket zu erproben: Paket mit absichtlich
falschem Hash hochgeladen, Gerät startete neu – und ist seither nicht mehr im Netz erreichbar (HTTP-Timeouts
über 40 Minuten, kein Fenster). Das Paket wurde nicht geflasht (die Oberfläche war vorher intakt), der Hänger
liegt also im OTA-Boot: Die Prüfung läuft vor dem Start des Webservers, ein Blockieren dort macht das Gerät
stumm. Verdacht: die PSA-Hash-Berechnung (`psa_crypto_init`/`psa_hash_*`) blockiert in dieser Umgebung; ohne
Zugriff auf das Gerät nicht verifizierbar.

**Zurückgerollt**: Die Hash-Prüfung samt Manifest-Erzeugung ist im Arbeitsbaum wieder entfernt (Stand
`2f341f99`, nur die belegte WebUI-Vollständigkeitsprüfung bleibt). Bis zur Klärung gilt: **keine Pakete mit
`manifest.json` ausliefern** – ohne Manifest überspringt die im Feld befindliche Firmware die Hash-Prüfung und
verhält sich wie bisher.

**Nächster Schritt für den Nutzer**: Gerät stromlos machen (kein Remote-Weg; die ATX-Pins des KVM sind nicht
aufgeklemmt). Danach prüfen, ob es normal bootet; ist das OTA-Paket noch in `/.ota_staged`, vor jedem weiteren
Update über den Dateiserver löschen.

**Aufgeklärt 18.12.2026**: Über USB-Serial am Proxmox-Host zeigte sich kein Hash-Hänger, sondern ein
Boot-Loop mit `A stack overflow in task taskOTAUpdate` beim Entpacken des liegengebliebenen Pakets. Ursache:
Der OTA-Task hatte nur 16 KB Stack, während `miniz` allein einen ~11 KB großen `tinfl_decompressor` auf den
Stack legt. Fix: 32 KB Stack (`server_ota.cpp`), Gerät per esptool geflasht, `/.ota_staged` geleert und das
Fix-Paket per OTA installiert. Firmware und WebUI melden wieder denselben Stand (`fix/ota-stack-9604f7c`),
`update_healthy=true`.
