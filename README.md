# 🌡️ Room Temp

**Let a cheap Wi-Fi temperature sensor drive your air conditioner.**
Room Temp is a small, dependency-free Python toolkit that talks to the
[Tuya Cloud OpenAPI](https://developer.tuya.com/en/docs/cloud) to read a
bedroom temperature sensor and switch an infrared-controlled AC on and off
— with proper hysteresis, a state file, and optional Telegram alerts.
An n8n workflow runs the check every 15 minutes, so the room cools itself
before you ever feel hot.

![Python](https://img.shields.io/badge/Python-3.9%2B-3776AB?logo=python&logoColor=white)
![Dependencies](https://img.shields.io/badge/dependencies-none-success)
![Tuya Cloud](https://img.shields.io/badge/Tuya-Cloud%20OpenAPI-FF4800)
![n8n](https://img.shields.io/badge/automation-n8n-EA4B71?logo=n8n&logoColor=white)
![License](https://img.shields.io/badge/license-MIT-green)

---

## ✨ What it does

- **Reads real room temperature** from a battery Wi-Fi temp/humidity sensor (Tuya `wsdcg` category) through the Tuya Cloud API — no hub, no local polling of the device.
- **Controls any IR appliance** paired with a Tuya Wi-Fi IR blaster: air conditioners (`infrared_ac`) and TVs (`infrared_tv`) appear in the cloud as *virtual devices* with settable power / mode / temperature / fan functions.
- **Runs a thermostat loop with hysteresis** (`thermo_guard.py`):
  - **≥ 25.0 °C** and AC off → turn the AC on, setpoint **22 °C**, cool mode.
  - **≤ 23.0 °C** and AC on *by the guard* → turn it off.
  - The 2 °C dead-band prevents on/off flapping, and the guard only ever switches off what it switched on — a manually started AC is left alone.
- **Notifies on Telegram** every time it acts (optional).
- **Zero dependencies** — Python standard library only, including the HMAC-SHA256 request signing Tuya requires.

## 🧠 How it works

```
 ┌──────────────────┐   reports every    ┌──────────────┐
 │ Temp/Humidity    │ ── few minutes ──▶ │  Tuya Cloud  │
 │ Sensor (battery) │      over Wi-Fi    │  OpenAPI     │
 └──────────────────┘                    └──────┬───────┘
                                                │ signed HTTPS
                          every 15 min          │ (HMAC-SHA256)
 ┌──────────────────┐   ┌────────────────┐      │
 │ n8n schedule     │──▶│ thermo_guard.py│──────┘
 │ trigger (cron)   │   │ reads sensor,  │
 └──────────────────┘   │ decides, acts  │
                        └───────┬────────┘
                                │ command via Tuya Cloud
                        ┌───────▼────────┐   IR blast   ┌─────────────┐
                        │ Wi-Fi IR       │ ───────────▶ │ Bedroom AC  │
                        │ Blaster        │              │ (any brand) │
                        └────────────────┘              └─────────────┘
```

Two facts make this design work:

1. **IR blasters create cloud-side virtual devices.** When you teach a Tuya
   IR blaster your AC remote, Tuya exposes a virtual `infrared_ac` device
   with real function codes — `power`, `mode`, `temp`, `wind` — that you can
   read and write through the standard device API, exactly like a native
   smart device.
2. **Battery sensors are sleepy.** A battery Wi-Fi sensor wakes up, reports,
   and sleeps again. You cannot poll it locally — but its latest reported
   values are always available from the cloud, which is all a 15-minute
   control loop needs.

## 🔌 Devices used

| Device | Tuya category | Role | Notes |
|---|---|---|---|
| Wi-Fi temperature & humidity sensor | `wsdcg` | The thermometer | Battery powered (reports `va_temperature` in **tenths** of a degree, `va_humidity` in %, `battery_percentage`). Reports periodically — expect a few minutes of lag, by design. |
| Wi-Fi IR blaster / universal remote | `wnykq` | The hands | One per room. Stays plugged in; relays IR commands to the real appliance. |
| Air conditioner (virtual) | `infrared_ac` | The muscle | Created automatically when the blaster learns the AC remote. Functions: `power` (`"0"`/`"1"`), `mode` (`0` = cool), `temp`, `wind`. |
| TV (virtual) | `infrared_tv` | Bonus | Same trick — power, volume, channels, source, all scriptable. |

Any brand of AC works as long as its remote can be learned by the blaster.

## 🚀 Setup

### 1. Create a Tuya cloud project

1. Sign up at [iot.tuya.com](https://iot.tuya.com) → **Cloud → Development → Create Cloud Project**.
2. Subscribe to the **IoT Core** API service (free tier is enough).
3. In the project, open **Devices → Link Tuya App Account**, and link the
   Smart Life / Tuya Smart app account where your devices live (scan the QR
   from the app). Your blasters, virtual devices and sensors then appear in
   the project.
4. Note the project's **Access ID** and **Access Secret**, and your account
   **UID** (shown on the linked-devices page).

### 2. Configure

```bash
export TUYA_CLIENT_ID="your-access-id"
export TUYA_UID="your-account-uid"
# either the secret directly…
export TUYA_SECRET="your-access-secret"
# …or in a file (default path ~/.tuya/secret):
mkdir -p ~/.tuya && echo "your-access-secret" > ~/.tuya/secret && chmod 600 ~/.tuya/secret
# if your project lives in another data center:
# export TUYA_BASE="https://openapi.tuyaus.com"   # US
# export TUYA_BASE="https://openapi.tuyacn.com"   # CN
# export TUYA_BASE="https://openapi.tuya
...[truncated 4398 chars]