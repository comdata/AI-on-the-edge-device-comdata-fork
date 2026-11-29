[Overview](_OVERVIEW.md) 

## REST API Endpoint: `recovery`

`http://IP-ADDRESS/recovery`

Status page built into the firmware. It reads nothing from the SD card, so it stays usable when the card or its
filesystem is broken and the normal WebUI cannot be served.

---

### General Information

* **HTTP Method**: `GET`
* **Content-Type**: `text/html`
* **Authentication**: same gate as the rest of the WebUI (session or Basic auth while enabled)

---

### What the page shows

* Firmware version and the WebUI version read from the card (`?` when unreadable)
* Whether the card is mounted, with free and total megabytes
* The reason for the last start (power on, software restart, panic, watchdog, brownout, …)
* Uptime and free heap
* Short instructions for a card that does not mount, plus a link to `/reboot`

The page is registered before the wildcard file routes so it cannot be swallowed by the static file handler.
It is a report: it changes no setting and starts no update.
