#!/usr/bin/env python3
"""
Scenariusze testowe Decision Engine

Symuluje różne scenariusze użytkownika aby przetestować system:
1. Osoba pracuje w pokoju
2. Osoba opuszcza pokój
3. Osoba wraca
4. Pokój pusty przez długi czas
"""

import paho.mqtt.client as mqtt
import json
import time
import os
from dotenv import load_dotenv

load_dotenv()

MQTT_BROKER = os.getenv("MQTT_BROKER", "localhost")
MQTT_PORT = int(os.getenv("MQTT_PORT", "1883"))

client = mqtt.Client()

def on_connect(client, userdata, flags, rc):
    if rc == 0:
        print("✓ Połączono z MQTT")
    else:
        print(f"✗ Błąd: {rc}")

def on_message(client, userdata, msg):
    payload = json.loads(msg.payload.decode())
    print(f"📥 [{msg.topic}] {json.dumps(payload)}")

client.on_connect = on_connect
client.on_message = on_message
client.connect(MQTT_BROKER, MQTT_PORT, 60)
client.loop_start()

def send_data(room: str, pir: int, temp: float, sound_dbfs: float):
    """Wyślij dane z sensora"""
    payload = {
        "device": f"xiao_s3_{room}",
        "seq": int(time.time()),
        "bme": {
            "ok": 1,
            "temp_c": temp,
            "hum_rh": 45.0,
            "press_hpa": 1013.0
        },
        "io": {
            "pir": pir,
            "limit1": 0,
            "limit2": 0
        },
        "audio": {
            "ok": 1,
            "rms": 0.001 if sound_dbfs > -80 else 0.0001,
            "dbfs": sound_dbfs
        }
    }
    
    topic = f"asbest/{room}/all"
    client.publish(topic, json.dumps(payload))
    
    print(f"📤 [{room}] PIR={pir}, Temp={temp}°C, Sound={sound_dbfs}dBFS")
    time.sleep(0.5)

def scenario_1_person_working():
    """Scenariusz 1: Osoba pracuje w pokoju (16-17°C → temp spada)"""
    print("\n" + "="*60)
    print("SCENARIUSZ 1: Osoba pracuje w pokoju")
    print("="*60)
    print("Oczekiwane decyzje:")
    print("  • Oświetlenie: ON (PIR=1)")
    print("  • Ogrzewanie: ON (temp <19°C)")
    print("")
    
    print("01:00 - Osoba wchodzi do pokoju")
    send_data("room1", 1, 16.5, -50)
    print("Decision Engine powinien:")
    print("  ✓ Włączyć ogrzewanie (heating=1)")
    print("  ✓ Włączyć oświetlenie (light=1)")
    print("")
    
    print("01:15 - Osoba pracuje, temperatura rośnie")
    for i in range(3):
        send_data("room1", 1, 18.0 + i, -45)
        time.sleep(2)
    
    print("01:30 - Temperatura osiągnęła 21°C - komfortowa")
    send_data("room1", 1, 21.0, -45)
    print("Decision Engine powinien:")
    print("  ✓ Wyłączyć ogrzewanie (heating=0)")
    print("  ✓ Utrzymywać oświetlenie (light=1)")

def scenario_2_person_leaves():
    """Scenariusz 2: Osoba opuszcza pokój"""
    print("\n" + "="*60)
    print("SCENARIUSZ 2: Osoba opuszcza pokój")
    print("="*60)
    print("Oczekiwane decyzje:")
    print("  • Oświetlenie: ON → OFF (z histerezą 20s)")
    print("  • Termostat: zmiana na tryb oszczędzania (<18°C)")
    print("")
    
    print("02:00 - Osoba pracuje normalnie")
    send_data("room1", 1, 21.0, -45)
    print("")
    
    print("02:05 - Osoba zaczyna opuszczać pokój (PIR=0)")
    send_data("room1", 0, 21.0, -60)
    print("Decision Engine powinien:")
    print("  ✓ Trzymać oświetlenie jeszcze włączone (histereza)")
    print("")
    
    print("02:10 - Pokój pusty, ale histereza trzyma")
    for i in range(3):
        send_data("room1", 0, 21.0 - i*0.5, -70)
        time.sleep(2)
    
    print("")
    print("02:20 - Histereza skończy się, światło się wyłączy")
    send_data("room1", 0, 20.5, -80)
    print("Decision Engine powinien:")
    print("  ✓ Wyłączyć oświetlenie (light=0)")
    print("  ✓ Włączyć wentylację gdy temp >18.5°C")

def scenario_3_person_returns():
    """Scenariusz 3: Osoba wraca do pokoju (po 30 min)"""
    print("\n" + "="*60)
    print("SCENARIUSZ 3: Osoba wraca do pokoju (po 30 minut)")
    print("="*60)
    print("Oczekiwane decyzje:")
    print("  • Oświetlenie: OFF → ON (PIR=1)")
    print("  • Ogrzewanie: ON (temp <19°C)")
    print("")
    
    print("02:45 - Pokój pusty, temperatura spadła do 17°C")
    send_data("room1", 0, 17.0, -90)
    print("Decision Engine: Light=OFF, Ventilation=OFF")
    print("")
    
    print("03:00 - Osoba wraca (PIR=1)")
    send_data("room1", 1, 17.0, -50)
    print("Decision Engine powinien:")
    print("  ✓ Włączyć oświetlenie natychmiast (light=1)")
    print("  ✓ Włączyć ogrzewanie (heating=1, temp=17°C)")
    print("")
    
    print("03:15 - Temperatura powoli rośnie")
    for temp in [18.0, 19.5, 20.5]:
        send_data("room1", 1, temp, -45)
        time.sleep(2)

def scenario_4_long_absence():
    """Scenariusz 4: Pokój pusty przez całą noc"""
    print("\n" + "="*60)
    print("SCENARIUSZ 4: Pokój pusty przez całą noc")
    print("="*60)
    print("Oczekiwane decyzje:")
    print("  • Oświetlenie: OFF")
    print("  • Termostat: Oszczędzanie energii (<18°C)")
    print("")
    
    print("22:00 - Noc, pokój pusty")
    send_data("room1", 0, 18.5, -90)
    print("Decision Engine powinien:")
    print("  ✓ Wyłączyć oświetlenie (light=0)")
    print("  ✓ Włączyć wentylację (temperature >18.5°C)")
    print("")
    
    print("23:00 - Dalej pusty, temperatura spada")
    send_data("room1", 0, 17.0, -90)
    print("Decision Engine powinien:")
    print("  ✓ Wyłączyć wszystko (wszystko wyłączone)")
    print("  ✓ Utrzymywać energooszczędny tryb")

def scenario_5_interference():
    """Scenariusz 5: Fałszywy alarm PIR (drzwi, wiatr, itp.)"""
    print("\n" + "="*60)
    print("SCENARIUSZ 5: Fałszywy alarm PIR")
    print("="*60)
    print("Oczekiwane zachowanie:")
    print("  • System NIE powinien reagować na pojedynczy sygnał PIR")
    print("  • Histereza i uśrednianie filtrują szum")
    print("")
    
    print("10:00 - Pokój pusty, histereza skończyła się")
    send_data("room1", 0, 19.0, -90)
    print("Decision Engine: Light=OFF")
    print("")
    
    print("10:01 - Krótki sygnał PIR (drzwi, kot, wiatr?)")
    send_data("room1", 1, 19.0, -80)
    time.sleep(1)
    send_data("room1", 0, 19.0, -90)  # Szybko powraca do 0
    
    print("Decision Engine powinien:")
    print("  ✓ Nie włączać światła (confidence jest niska)")
    print("  ✓ Uśrednianie 15 pomiarów chroni przed fałszami")

def main():
    print("\n" + "🎬 SCENARIUSZE TESTOWE DECISION ENGINE".center(60))
    print("Upewnij się że Decision Engine jest uruchomiony!")
    print("Terminal 1: python3 decision_engine.py")
    print("Terminal 2 (tutaj): python3 test_scenarios.py")
    
    try:
        input("\n(naciśnij Enter aby zacząć scenariusz 1)")
        scenario_1_person_working()
        
        input("\n(naciśnij Enter aby zacząć scenariusz 2)")
        scenario_2_person_leaves()
        
        input("\n(naciśnij Enter aby zacząć scenariusz 3)")
        scenario_3_person_returns()
        
        input("\n(naciśnij Enter aby zacząć scenariusz 4)")
        scenario_4_long_absence()
        
        input("\n(naciśnij Enter aby zacząć scenariusz 5)")
        scenario_5_interference()
        
        print("\n" + "="*60)
        print("✅ Wszystkie scenariusze zostały wykonane!")
        print("Sprawdź logi Decision Engine aby zobaczyć decyzje")
        print("="*60 + "\n")
        
    except KeyboardInterrupt:
        print("\n\n✓ Przerwano")
    finally:
        client.loop_stop()
        client.disconnect()

if __name__ == "__main__":
    main()
