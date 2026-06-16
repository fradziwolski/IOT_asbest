# MQTT Room Dashboard

A real-time dashboard for monitoring sensor data (temperature, humidity, pressure, presence) from ESP32 via MQTT protocol.

## Requirements

- **Python** 3.7 or higher
- **MQTT Broker** (e.g., Mosquitto)
- **ESP32** with BME280 sensors (temperature, humidity, pressure)
- **Motion sensor** for presence detection

### Python Dependencies

All required packages are listed in `requirements.txt`:
- Flask 2.3.3
- paho-mqtt 1.6.1
- python-dotenv 1.0.0

## Installation

1. **Install Python dependencies:**
```bash
source venv/bin/activate
pip install -r requirements.txt
```

2. **Configure MQTT (edit `.env`):**
```env
MQTT_BROKER=localhost         # IP or hostname of MQTT broker
MQTT_PORT=1883                # MQTT broker port
MQTT_USERNAME=                # (optional) MQTT username
MQTT_PASSWORD=                # (optional) MQTT password

TOPIC_TEMP=room/sensors/temperature
TOPIC_PRESSURE=room/sensors/pressure
TOPIC_HUMIDITY=room/sensors/humidity
TOPIC_PRESENCE=room/sensors/presence
```

## Running

### Option 1: Direct Execution
```bash
source venv/bin/activate
python mqtt_dashboard.py
```

The dashboard will be available at: **http://localhost:5000**

### Option 2: Using the run script
```bash
./run.sh
```

### Option 3: Using Docker Compose
```bash
docker-compose up -d
```

## Testing Without ESP32

To test the dashboard without real hardware, run the sensor simulator:

```bash
source venv/bin/activate
python test_mqtt.py
```

This will send sample data to the MQTT broker every 5 seconds.

## MQTT Topics

Configure your ESP32 to publish to these topics:

```
room/sensors/temperature   → Float value in °C
room/sensors/humidity      → Float value in %
room/sensors/pressure      → Float value in hPa
room/sensors/presence      → 0 or 1 (boolean)
```

## systemd Service

To run the dashboard as a system service:

```bash
sudo cp mqtt-dashboard.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable mqtt-dashboard
sudo systemctl start mqtt-dashboard
```

View logs:
```bash
sudo journalctl -u mqtt-dashboard -f
```

---

**Created:** June 2026
