#!/usr/bin/env python3
"""
Odbiornik danych MQTT z ESP32S3
Odbiera temperaturę, wilgotność i obecność (czujnik ruchu PIR)
"""

import paho.mqtt.client as mqtt
import json
from datetime import datetime
import time

# Konfiguracja MQTT
MQTT_BROKER = "localhost"  # lub "10.42.0.1" jeśli łączysz z innego urządzenia
MQTT_PORT = 1883
MQTT_KEEPALIVE = 60

# Topiki MQTT - dostosuj do swoich potrzeb
TOPIC_BASE = "esp32/sensors"
TOPIC_TEMPERATURE = f"{TOPIC_BASE}/temperature"
TOPIC_HUMIDITY = f"{TOPIC_BASE}/humidity"
TOPIC_PRESENCE = f"{TOPIC_BASE}/presence"
TOPIC_ALL = f"{TOPIC_BASE}/all"  # Jeśli ESP32 wysyła wszystko w jednym JSON

# Przechowywanie ostatnich odczytów
last_data = {
    "temperature": None,
    "humidity": None,
    "presence": None,
    "last_update": None
}

def on_connect(client, userdata, flags, rc):
    """Callback wywoływany po połączeniu z brokerem"""
    if rc == 0:
        print(f"✓ Połączono z brokerem MQTT ({MQTT_BROKER}:{MQTT_PORT})")
        
        # Subskrybuj wszystkie topiki
        client.subscribe(f"{TOPIC_BASE}/#")
        print(f"✓ Nasłuchuję na: {TOPIC_BASE}/#")
        print("-" * 60)
    else:
        print(f"✗ Błąd połączenia. Kod: {rc}")
        error_messages = {
            1: "Nieprawidłowa wersja protokołu",
            2: "Nieprawidłowy identyfikator klienta",
            3: "Serwer niedostępny",
            4: "Złe dane uwierzytelniające",
            5: "Brak autoryzacji"
        }
        print(f"  {error_messages.get(rc, 'Nieznany błąd')}")

def on_disconnect(client, userdata, rc):
    """Callback wywoływany po rozłączeniu"""
    if rc != 0:
        print(f"⚠ Nieoczekiwane rozłączenie. Kod: {rc}")
        print("  Próba ponownego połączenia...")

def on_message(client, userdata, msg):
    """Callback wywoływany po otrzymaniu wiadomości"""
    try:
        topic = msg.topic
        payload = msg.payload.decode('utf-8')
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        
        # Sprawdź czy to JSON
        try:
            data = json.loads(payload)
            is_json = True
        except json.JSONDecodeError:
            data = payload
            is_json = False
        
        # Parsuj dane w zależności od topiku
        if topic == TOPIC_TEMPERATURE:
            last_data["temperature"] = float(data) if not is_json else data
            print(f"[{timestamp}] 🌡️  Temperatura: {last_data['temperature']}°C")
            
        elif topic == TOPIC_HUMIDITY:
            last_data["humidity"] = float(data) if not is_json else data
            print(f"[{timestamp}] 💧 Wilgotność: {last_data['humidity']}%")
            
        elif topic == TOPIC_PRESENCE:
            last_data["presence"] = int(data) if not is_json else data
            status = "WYKRYTO RUCH" if last_data["presence"] else "Brak ruchu"
            emoji = "👤" if last_data["presence"] else "  "
            print(f"[{timestamp}] {emoji} Obecność: {status}")
            
        elif topic == TOPIC_ALL and is_json:
            # Wszystkie dane w jednym JSON
            last_data["temperature"] = data.get("temperature", data.get("temp", None))
            last_data["humidity"] = data.get("humidity", None)
            last_data["presence"] = data.get("presence", data.get("motion", None))
            
            print(f"[{timestamp}] 📦 Dane:")
            print(f"  🌡️  Temperatura: {last_data['temperature']}°C")
            print(f"  💧 Wilgotność: {last_data['humidity']}%")
            status = "WYKRYTO RUCH" if last_data["presence"] else "Brak ruchu"
            print(f"  👤 Obecność: {status}")
            
        else:
            # Nieznany topik
            print(f"[{timestamp}] 📨 {topic}: {payload}")
        
        last_data["last_update"] = timestamp
        
        # Opcjonalnie: zapis do pliku lub bazy danych
        # save_to_database(last_data)
        
    except Exception as e:
        print(f"✗ Błąd parsowania wiadomości: {e}")
        print(f"  Topic: {msg.topic}")
        print(f"  Payload: {msg.payload}")

def print_summary():
    """Wyświetl podsumowanie ostatnich danych"""
    print("\n" + "=" * 60)
    print("📊 OSTATNIE ODCZYTY:")
    print("=" * 60)
    if last_data["last_update"]:
        print(f"Ostatnia aktualizacja: {last_data['last_update']}")
        print(f"🌡️  Temperatura: {last_data['temperature']}°C" if last_data['temperature'] else "🌡️  Temperatura: Brak danych")
        print(f"💧 Wilgotność: {last_data['humidity']}%" if last_data['humidity'] else "💧 Wilgotność: Brak danych")
        if last_data['presence'] is not None:
            status = "WYKRYTO RUCH" if last_data['presence'] else "Brak ruchu"
            print(f"👤 Obecność: {status}")
        else:
            print("👤 Obecność: Brak danych")
    else:
        print("Brak danych z ESP32")
    print("=" * 60 + "\n")

def main():
    """Główna funkcja"""
    print("=" * 60)
    print("🚀 ESP32S3 → RPi MQTT Receiver")
    print("=" * 60)
    print(f"Broker: {MQTT_BROKER}:{MQTT_PORT}")
    print(f"Topiki: {TOPIC_BASE}/#")
    print("=" * 60 + "\n")
    
    # Utwórz klienta MQTT
    client = mqtt.Client(client_id="rpi_receiver", clean_session=True)
    
    # Opcjonalnie: ustaw dane uwierzytelniające jeśli broker tego wymaga
    # client.username_pw_set(username="user", password="pass")
    
    # Przypisz callbacki
    client.on_connect = on_connect
    client.on_disconnect = on_disconnect
    client.on_message = on_message
    
    try:
        # Połącz z brokerem
        print("Łączenie z brokerem MQTT...")
        client.connect(MQTT_BROKER, MQTT_PORT, MQTT_KEEPALIVE)
        
        # Uruchom pętlę w tle
        client.loop_start()
        
        # Główna pętla - wyświetlaj podsumowanie co 30 sekund
        counter = 0
        while True:
            time.sleep(30)
            counter += 1
            if counter % 1 == 0:  # Co 30 sekund
                print_summary()
                
    except KeyboardInterrupt:
        print("\n⚠ Zatrzymano przez użytkownika")
        print_summary()
        
    except Exception as e:
        print(f"\n✗ Błąd: {e}")
        
    finally:
        client.loop_stop()
        client.disconnect()
        print("✓ Rozłączono z brokerem MQTT")

if __name__ == "__main__":
    main()
