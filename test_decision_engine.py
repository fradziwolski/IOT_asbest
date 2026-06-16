#!/usr/bin/env python3
"""
Test Decision Engine - Testuje całą logikę bez realnych ESP32
"""

import json
import time
import math
from decision_engine import (
    DecisionEngine,
    PresenceDetector,
    ThermostatController,
    LightController,
)

def test_presence_detector():
    """Test detektora obecności"""
    print("\n" + "="*60)
    print("TEST 1: Presence Detector")
    print("="*60)
    
    detector = PresenceDetector(window_size=5, decay_time=10)
    
    # Scenario 1: Nikt nie ma być
    print("\n[Scenario 1] Nikt w pokoju")
    for i in range(5):
        detector.update(0, -100)
        print(f"  Iter {i+1}: PIR=0, Confidence={detector.get_confidence():.2f}, Occupied={detector.is_occupied()}")
    
    # Scenario 2: Ktoś wchodzi
    print("\n[Scenario 2] Osoba wchodzi (PIR=1)")
    for i in range(8):
        detector.update(1, -50)
        print(f"  Iter {i+1}: PIR=1, Confidence={detector.get_confidence():.2f}, Occupied={detector.is_occupied()}")
    
    # Scenario 3: Osoba wychodzi (PIR=0, ale histereza trzyma)
    print("\n[Scenario 3] Osoba wychodzi (PIR=0)")
    detector.last_presence_time = time.time() - 5  # Symuluj 5s temu
    for i in range(12):
        detector.update(0, -100)
        print(f"  Iter {i+1}: PIR=0, Confidence={detector.get_confidence():.2f}, Occupied={detector.is_occupied()}")
        time.sleep(0.5)  # Czekaj 0.5s pomiędzy iteracjami (symuluj 5s realnych)

def test_thermostat():
    """Test termostat controllera"""
    print("\n" + "="*60)
    print("TEST 2: Thermostat Controller")
    print("="*60)
    
    thermostat = ThermostatController()
    
    test_cases = [
        (20.5, True, "Ktoś jest, temp OK (20.5°C)"),
        (18.5, True, "Ktoś jest, temp niska (18.5°C) - OGRZEWANIE"),
        (23.0, True, "Ktoś jest, temp wysoka (23°C) - WENTYLACJA"),
        (20.0, False, "Nikogo, temp OK (20°C) - WENTYLACJA"),
        (17.0, False, "Nikogo, temp niska (17°C) - OK"),
    ]
    
    for temp, occupied, description in test_cases:
        thermostat.update(temp, occupied)
        outputs = thermostat.get_outputs()
        print(f"  {description}")
        print(f"    → Heating={outputs['heating']}, Ventilation={outputs['ventilation']}")

def test_light_controller():
    """Test kontroler oświetlenia"""
    print("\n" + "="*60)
    print("TEST 3: Light Controller")
    print("="*60)
    
    light = LightController(decay_time=3)
    
    # Scenario 1: PIR=1
    print("\n[Scenario 1] PIR=1 - zapal światło")
    light.update(1, 0.0)
    print(f"  PIR=1, Confidence=0.0 → Light={light.get_output()}")
    
    # Scenario 2: PIR=0 ale wysokie confidence
    print("\n[Scenario 2] PIR=0 ale confidence=0.8 (histereza)")
    light.update(0, 0.8)
    print(f"  PIR=0, Confidence=0.8 → Light={light.get_output()}")
    
    # Scenario 3: PIR=0, confidence pada (decay)
    print("\n[Scenario 3] PIR=0, confidence pada poniżej threshold")
    light.update(0, 0.3)
    print(f"  PIR=0, Confidence=0.3 → Light={light.get_output()}")

def test_full_engine():
    """Test pełnego Decision Engine"""
    print("\n" + "="*60)
    print("TEST 4: Full Decision Engine")
    print("="*60)
    
    engine = DecisionEngine("test_room")
    
    # Symuluj dane z ESP32
    test_data_sequences = [
        {
            "name": "Ktoś pracuje w pokoju (temp OK)",
            "io": {"pir": 1, "limit1": 0, "limit2": 0},
            "bme": {"ok": 1, "temp_c": 21.0, "hum_rh": 45.0, "press_hpa": 1013.0},
            "audio": {"ok": 1, "rms": 0.01, "dbfs": -40.0},
        },
        {
            "name": "Pokój pusty (temp wysoka)",
            "io": {"pir": 0, "limit1": 0, "limit2": 0},
            "bme": {"ok": 1, "temp_c": 23.5, "hum_rh": 40.0, "press_hpa": 1013.0},
            "audio": {"ok": 1, "rms": 0.0001, "dbfs": -80.0},
        },
        {
            "name": "Ktoś wraca (temp do regulacji)",
            "io": {"pir": 1, "limit1": 0, "limit2": 0},
            "bme": {"ok": 1, "temp_c": 19.5, "hum_rh": 50.0, "press_hpa": 1013.0},
            "audio": {"ok": 1, "rms": 0.005, "dbfs": -50.0},
        },
    ]
    
    for seq_num, test_data in enumerate(test_data_sequences, 1):
        print(f"\n[Sekwencja {seq_num}] {test_data['name']}")
        engine.update_sensors(test_data["io"], test_data["bme"], test_data["audio"])
        
        # Powtórz decyzję kilka razy aby uśrednić
        for _ in range(5):
            decision = engine.make_decision()
        
        print(f"  Temperatura: {engine.temperature}°C")
        print(f"  PIR: {engine.pir}")
        print(f"  Dźwięk (dBFS): {engine.sound_level:.1f}")
        print(f"  Pewność obecności: {decision['presence_confidence']:.2f}")
        print(f"  Zajęte: {'TAK' if decision['is_occupied'] else 'NIE'}")
        print(f"  Decyzje:")
        print(f"    • Ogrzewanie (LED1): {decision['heating']}")
        print(f"    • Wentylacja (LED2): {decision['ventilation']}")
        print(f"    • Oświetlenie (LED3): {decision['light']}")
        
        cmd = engine.get_mqtt_command()
        print(f"  MQTT Komenda: {json.dumps(cmd)}")

def main():
    print("\n" + "🧪 DECISION ENGINE TEST SUITE 🧪".center(60))
    
    test_presence_detector()
    test_thermostat()
    test_light_controller()
    test_full_engine()
    
    print("\n" + "="*60)
    print("✅ Wszystkie testy ukończone!")
    print("="*60 + "\n")

if __name__ == "__main__":
    main()
