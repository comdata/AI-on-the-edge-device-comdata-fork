[Overview](_OVERVIEW.md) 

## REST API Endpoint: `ota`

`http://IP-ADDRESS/ota`

Perform an Over-The-Air (OTA) update

The firmware or OTA package is sent directly as the `POST` request body. 
No query parameters or additional requests are required.

### Request

- **Method:** `POST`
- **Endpoint:** `/ota/<filename>`
- **Parameter:** `filename` (URL-encoded)
- **Body:**
  - OTA firmware package (Firmware image + WebUI assets)
  - MCU firmware image (ESP-format)

Supported file types:

| Extension | Description |
|---|---|
| `.ZIP` | OTA package containing firmware image and WebUI assets |
| `.BIN` | MCU firmware image |


If the SD card cannot hold the package plus its extracted contents, the upload is refused with
`507 Insufficient Storage` and a message naming the free and required kilobytes. Nothing is written in
that case. The same check runs before a `POST /ota/pull` download starts.

The OTA handler automatically:

1. Receives the uploaded file
2. Determines the file type
3. Validates the uploaded content
4. Stages and processes the update
5. Safely extracts and promotes files
6. Installs firmware to the OTA partition
7. Performs firmware rollback validation (Pre-condition: latest bootloader, to be flashed manually)


### Response

- Content type: `text/html`
- Content:
  - On success: `success: Upload successful. Device reboots to process OTA package`
  - On failure: An appropriate HTTP error response is returned

---

### Update state: `GET /ota_health`

Read-only view of the update state. It changes nothing and never triggers an update.

- **Method:** `GET`
- **Content-Type:** `application/json`

```json
{
  "firmware_version": "feat/example-abc1234",
  "running_partition": "ota_0",
  "image_state": "valid",
  "reset_reason": "software",
  "uptime_s": 412,
  "free_heap": 1648246,
  "staged_package": false,
  "html_version": "feat/example-abc1234",
  "version_match": true,
  "cycles_completed": 3,
  "update_healthy": true
}
```

| Field | Meaning |
|---|---|
| `running_partition` | Partition label the firmware runs from (`ota_0`/`ota_1`) |
| `image_state` | `new`, `pending_verify`, `valid`, `invalid`, `aborted`, `undefined`; with the legacy bootloader it stays `new`, because rollback is not supported |
| `reset_reason` | Why the device started last: `power_on`, `software`, `panic`, `task_watchdog`, `brownout`, … |
| `staged_package` | `true` while a downloaded or uploaded package still waits in `/.ota_staged`; it is processed again on the next boot |
| `html_version`, `version_match` | Version of the WebUI on the SD card and whether it equals the firmware version; `false` means an update installed the firmware but not its assets |
| `cycles_completed`, `update_healthy` | Full cycles since boot and the health gate after an update: healthy means the versions match, at least one cycle ran and the last start was not a panic, watchdog or brownout. A report, not a rollback decision |
| `staged_package_size`, `staged_html_version` | Only present while a package waits |

Use it after a deployment to confirm the new firmware and WebUI are in place and that no package is left behind.
`AIOE_USER=… AIOE_PASSWORD=… python3 tools/device_check.py --expect-version <version>` runs exactly these checks
plus the cadence and the diagnostics page and exits non-zero on a mismatch.
