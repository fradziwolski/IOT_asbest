#!/usr/bin/env python3
"""
Instrukcja szybkiego startu - Dashboard MQTT
"""

WELCOME = """
╔════════════════════════════════════════════════════════════════╗
║                   MQTT DASHBOARD - SETUP                       ║
║              📊 Monitorowanie danych z ESP32                  ║
╚════════════════════════════════════════════════════════════════╝

🎉 Dashboard został pomyślnie zainstalowany!

═══════════════════════════════════════════════════════════════

1️⃣  KONFIGURACJA MQTT BROKERA
────────────────────────────────────────────────────────────────

Edytuj plik .env:
   
   MQTT_BROKER=localhost    (zmień na IP brokera MQTT)
   MQTT_PORT=1883
   MQTT_USERNAME=           (opcjonalnie)
   MQTT_PASSWORD=           (opcjonalnie)

Topicy są już skonfigurowane:
   • TOPIC_TEMP = room/sensors/temperature
   • TOPIC_PRESSURE = room/sensors/pressure
   • TOPIC_HUMIDITY = room/sensors/humidity
   • TOPIC_PRESENCE = room/sensors/presence


2️⃣  URUCHOMIENIE BROKERA MQTT (jeśli go nie masz)
────────────────────────────────────────────────────────────────

Zainstaluj Mosquitto:
   sudo apt-get install mosquitto

Uruchom:
   sudo systemctl start mosquitto
   sudo systemctl enable mosquitto


3️⃣  URUCHOMIENIE DASHBOARDA
────────────────────────────────────────────────────────────────

Opcja A - Bezpośrednio:
   ./run.sh
   
   lub
   
   source venv/bin/activate
   python mqtt_dashboard.py

Opcja B - Z systemdem (Linux):
   sudo cp mqtt-dashboard.service /etc/systemd/system/
   sudo systemctl daemon-reload
   sudo systemctl enable mqtt-dashboard
   sudo systemctl start mqtt-dashboard

Opcja C - Docker Compose:
   docker-compose up -d


4️⃣  TESTOWANIE
────────────────────────────────────────────────────────────────

Bez ESP32 - uruchom symulator:
   source venv/bin/activate
   python test_mqtt.py

Dashboard będzie dostępny na:
   🌐 http://localhost:5000


5️⃣  KONFIGURACJA ESP32
────────────────────────────────────────────────────────────────

Wyślij dane na topice:
   
   room/sensors/temperature   → 23.5
   room/sensors/humidity      → 45.2
   room/sensors/pressure      → 1013.5
   room/sensors/presence      → 1 (lub 0)

Użyj biblioteki PubSubClient dla Arduino IDE.


═══════════════════════════════════════════════════════════════

📚 PLIKI PROJEKTU:
   • mqtt_dashboard.py   - Backend Flask + MQTT
   • templates/index.html - Frontend HTML
   • static/style.css    - Style CSS
   • static/script.js    - JavaScript
   • test_mqtt.py        - Symulator ESP32
   • .env                - Konfiguracja

📖 Więcej informacji: README.md

═══════════════════════════════════════════════════════════════

✅ Gotowe do użycia! Powodzenia! 🚀

"""

if __name__ == "__main__":
    print(WELCOME)
