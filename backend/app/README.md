# Smart Scale Backend — Setup & Run Guide

Backend service for the **Smart Scale** project (FastAPI + MQTT + OpenCV + ML Classification + Web Dashboard).

---

## 1. Start the MQTT Broker (Mosquitto)

Start **Mosquitto** using the project configuration file (`listener 1883 0.0.0.0`, `allow_anonymous true`):

```powershell
cd C:\Users\ASUS\Desktop\smart-scale
Stop-Service mosquitto -ErrorAction SilentlyContinue
& "C:\Program Files\mosquitto\mosquitto.exe" -c .\mosquitto.conf -v
```

> **Note:** If you see `Only one usage of each socket address`, another Mosquitto instance is already running on port `1883`.

---

## 2. Allow Port `1883` in Windows Firewall (One-Time Setup)

Run **PowerShell as Administrator** so the **ESP32-CAM** can reach the broker on your PC:

```powershell
netsh advfirewall firewall add rule name="MQTT 1883" dir=in action=allow protocol=TCP localport=1883
```

---

## 3. Verify Host IP & Match with ESP32 Firmware

Get your PC's **Wi-Fi** IPv4 address:

```powershell
Get-NetIPAddress -AddressFamily IPv4 -InterfaceAlias "Wi-Fi" | Select-Object IPAddress
```

Make sure `Config.h` in the ESP32 firmware matches:
- `BROKER_IP` = your PC's Wi-Fi IPv4 address
- `BROKER_PORT` = `1883`
- `WIFI_SSID` / `WIFI_PASSWORD` = a **2.4 GHz** Wi-Fi network (ESP32 does not support 5 GHz)

---

## 4. Run the FastAPI Backend

> **Important:** Always run with the project's `.venv` Python because it contains **`scikit-learn 1.10.0`**, required for `smart_scale_vote_inference.joblib`.

Open a new terminal (keep Mosquitto running in the first one):

```powershell
cd C:\Users\ASUS\Desktop\smart-scale\backend
..\.venv\Scripts\python.exe -m uvicorn app.main:app --host 0.0.0.0 --port 8000
```

Open the dashboard in your browser:
- `http://127.0.0.1:8000`
- or `http://localhost:8000`

---

## 5. Install Dependencies (Fresh Setup)

```powershell
cd C:\Users\ASUS\Desktop\smart-scale\backend
..\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

---

## 6. MQTT Topics & API Endpoints

### MQTT Topics
| Topic | Direction | Description |
| :--- | :--- | :--- |
| `scale/events` | ESP32 -> Backend | Weight events: `ITEM_PLACED`, `WEIGHT_UPDATE`, `ITEM_REMOVED`, `MANUAL_CAPTURE` |
| `scale/commands` | Backend -> ESP32 | Control commands: `TARE` (remote zeroing) |

### REST Endpoints
| Endpoint | Method | Description |
| :--- | :--- | :--- |
| `/` | `GET` | Web dashboard UI |
| `/status` | `GET` | Current state (weight, label, confidence, calories, active model) |
| `/capture/manual` | `POST` | Capture a frame from the webcam and run inference |
| `/predict/image` | `POST` | Upload a custom image for classification and calorie estimation |
| `/scale/tare` | `POST` | Publish `TARE` command to ESP32 and reset local state |
| `/settings/auto-detect` | `POST` | Toggle auto detection (`{"enabled": true/false}`) |
| `/models` | `GET` | List available `.joblib` models in `models/` and active model |
| `/models/select` | `POST` | Switch the active model (`{"model_name": "..."}`) |
| `/camera/snapshot` | `GET` | Latest JPEG frame from the camera |
| `/camera/stream` | `GET` | Live MJPEG stream |
| `/ws` | `WebSocket` | Real-time status updates |

---

## 7. Supported Models (`backend/models/`)

Classes (6): `apple`, `banana`, `lemon`, `onion`, `potato`, `tomato`.

- **`smart_scale_vote_inference.joblib`** *(default)*: 6-model majority-vote ensemble (`Decision_Tree`, `AdaBoost`, `Naive_Bayes`, `Logistic_Regression`, `KNN`, `SVM`) with `tie_breaker = SVM`. Confidence is the fraction of agreeing models.
- **`smart_scale_svm_inference.joblib`**: Single SVM pipeline.

You can switch models live from the dashboard or change defaults in `backend/config.yaml`.

---

## 8. Troubleshooting

- **`Failed to load 'smart_scale_vote_inference.joblib' with scikit-learn 1.8.0`:**
  The server was launched using a global Python instead of `.venv`. Restart using:
  `..\.venv\Scripts\python.exe -m uvicorn app.main:app --host 0.0.0.0 --port 8000`
- **`[WIFI] Connecting... status=0` on ESP32:**
  Ensure the hotspot/router is set to **2.4 GHz** and **WPA2-Personal**, and double-check SSID/password in `Config.h`.
- **`MQTT: Offline` or ESP32 cannot connect:**
  Verify Mosquitto is running with `.\mosquitto.conf`, port `1883` is allowed in Windows Firewall, and `BROKER_IP` matches your current Wi-Fi IPv4.
- **Camera fails to open:**
  Update `camera.index` in `backend/config.yaml` (try `0`, `1`, or `2`).
