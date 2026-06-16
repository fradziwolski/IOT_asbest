#!/usr/bin/env python3
"""
Test LED na ESP32 - wysyła komendy MQTT i sprawdza reakcję
"""

import paho.mqtt.client as mqtt
import json
import time
import sys

def on_connect(client, userdata, flags, rc):
    if rc == 0:
        print("✓ Połączono z MQTT")
        # Subskrybuj topiki do obserwacji
        client.subscribe("asbest/room1/all")
        client.subscribe("asbest/room2/all")
    else:
        print(f"✗ Błąd połączenia: {rc}")

def on_message(client, userdata, msg):
    try:
        payload = json.loads(msg.payload.decode())
        if "/all" in msg.topic:
            # Wyświetl dane z ESP32
            device = payload.get("device", "?")
            print(f"📥 [{device}] Dane z ESP32 otrzymane")
    except:
        pass

def send_test_command(client, room, heating, ventilation, light):
    """Wyślij testową komendę"""
    topic = f"asbest/{room}/cmd"
    payload = {
        "heating": heating,
        "ventilation": ventilation,
        "light": light,
        "sequence": int(time.time())
    }
    
    print(f"\n📤 Wysyłam do {topic}:")
    print(f"   Heating={heating}, Ventilation={ventilation}, Light={light}")
    
    client.publish(topic, json.dumps(payload))
    time.sleep(0.5)

def main():
    print("🔧 TEST LED NA ESP32")
    print("="*60)
    
    client = mqtt.Client()
    client.on_connect = on_connect
    client.on_message = on_message
    
    try:
        client.connect("localhost", 1883, 60)
        client.loop_start()
        time.sleep(2)
        
        print("\n1️⃣ Test: Wszystkie LED ON")
        send_test_command(client, "room1", 1, 1, 1)
        print("   → Sprawdź czy wszystkie LED zapalają się na ESP32")
        time.sleep(3)
        
        print("\n2️⃣ Test: Wszystkie LED OFF")
        send_test_command(client, "room1", 0, 0, 0)
        print("   → Sprawdź czy wszystkie LED gasną")
        time.sleep(3)
        
        print("\n3️⃣ Test: Tylko ogrzewanie ON")
        send_test_command(client, "room1", 1, 0, 0)
        print("   → Sprawdź czy tylko LED D7 (ogrzewanie) świeci")
        time.sleep(3)
        
        print("\n4️⃣ Test: Tylko wentylacja ON")
        send_test_command(client, "room1", 0, 1, 0)
        print("   → Sprawdź czy tylko LED D8 (wentylacja) świeci")
        time.sleep(3)
        
        print("\n5️⃣ Test: Tylko oświetlenie ON")
        send_test_command(client, "room1", 0, 0, 1)
        print("   → Sprawdź czy tylko LED D11 (oświetlenie) świeci")
        time.sleep(3)
        
        print("\n6️⃣ Reset: Wszystkie OFF")
        send_test_command(client, "room1", 0, 0, 0)
        
        print("\n" + "="*60)
        print("✅ Testy zakończone!")
        print("\nJeśli LED nie zapalają się, sprawdź:")
        print("  1. Serial Monitor ESP32 (platformio device monitor)")
        print("  2. Czy ESP32 jest podłączone do WiFi")
        print("  3. Czy ESP32 subskrybuje asbest/room1/cmd")
        print("  4. Czy callback onMqttMessage jest wywoływany")
        print("  5. Czy GPIO są prawidłowo skonfigurowane")
        
    except KeyboardInterrupt:
        print("\n\n✓ Przerwano")
    except Exception as e:
        print(f"\n✗ Błąd: {e}")
    finally:
        client.loop_stop()
        client.disconnect()

if __name__ == "__main__":
    main()
