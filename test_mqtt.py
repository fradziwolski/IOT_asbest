#!/usr/bin/env python3
"""
Skrypt testowy - symuluje sensory ESP32 wysyłające dane via MQTT
Przydatny do testowania dashboarda bez realnego urządzenia
"""

import paho.mqtt.client as mqtt
import time
import random
from dotenv import load_dotenv
import os

load_dotenv()

MQTT_BROKER = os.getenv("MQTT_BROKER", "localhost")
MQTT_PORT = int(os.getenv("MQTT_PORT", "1883"))
MQTT_USERNAME = os.getenv("MQTT_USERNAME", "")
MQTT_PASSWORD = os.getenv("MQTT_PASSWORD", "")

TOPICS = {
    "temperature": os.getenv("TOPIC_TEMP", "room/sensors/temperature"),
    "pressure": os.getenv("TOPIC_PRESSURE", "room/sensors/pressure"),
    "humidity": os.getenv("TOPIC_HUMIDITY", "room/sensors/humidity"),
    "presence": os.getenv("TOPIC_PRESENCE", "room/sensors/presence"),
}

def on_connect(client, userdata, flags, rc):
    if rc == 0:
        print("✓ Klient testowy połączony z brokerem")
    else:
        print(f"✗ Błąd połączenia. Kod: {rc}")

def simulate_sensors(client):
    """Symuluj odczyt sensorów"""
    print("🚀 Uruchomiono symulację sensorów. Wysyłam dane co 5 sekund...")
    print(f"   Broker: {MQTT_BROKER}:{MQTT_PORT}\n")
    
    try:
        while True:
            # Symuluj dane z trendem
            temp = 20 + random.gauss(0, 1)  # ~20°C
            humidity = 45 + random.gauss(0, 5)  # ~45%
            pressure = 1013 + random.gauss(0, 2)  # ~1013 hPa
            presence = 1 if random.random() > 0.3 else 0  # 70% obecności
            
            # Ogranicz zakresy
            temp = max(10, min(40, temp))
            humidity = max(0, min(100, humidity))
            pressure = max(950, min(1050, pressure))
            
            # Wyślij dane
            client.publish(TOPICS["temperature"], f"{temp:.1f}")
            client.publish(TOPICS["humidity"], f"{humidity:.1f}")
            client.publish(TOPICS["pressure"], f"{pressure:.1f}")
            client.publish(TOPICS["presence"], str(int(presence)))
            
            print(f"📤 Temperatura: {temp:.1f}°C | Wilgotność: {humidity:.1f}% | Ciśnienie: {pressure:.1f} hPa | Obecność: {'TAK' if presence else 'NIE'}")
            
            time.sleep(5)
    
    except KeyboardInterrupt:
        print("\n\n✓ Symulacja zatrzymana")
        client.disconnect()

if __name__ == "__main__":
    client = mqtt.Client()
    client.on_connect = on_connect
    
    if MQTT_USERNAME and MQTT_PASSWORD:
        client.username_pw_set(MQTT_USERNAME, MQTT_PASSWORD)
    
    try:
        client.connect(MQTT_BROKER, MQTT_PORT, keepalive=60)
        client.loop_start()
        time.sleep(1)  # Czekaj na połączenie
        simulate_sensors(client)
    except Exception as e:
        print(f"✗ Błąd: {e}")
    finally:
        client.loop_stop()
