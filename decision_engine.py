#!/usr/bin/env python3
"""
Decision Engine - Kontekstowy Bandyta (Multi-Armed Bandit)
Lightweight Reinforcement Learning do podejmowania decyzji o:
1. Ogrzewaniu (zwiększanie temperatury) - LED 1
2. Wentylacji (obniżenie temperatury) - LED 2
3. Oświetleniu - LED 3

Na podstawie:
- Centralizowanej logiki presence_decision.py
- Temperatury z czujnika
"""

import json
import sqlite3
import threading
import time
from datetime import datetime, timedelta
from paho.mqtt import client as mqtt_client
from dotenv import load_dotenv
import os
import math
import logging

# Import centralizowanej logiki
from presence_decision import get_or_create_decider

# ========================
# Logging
# ========================
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger("DecisionEngine")

load_dotenv()

# ========================
# Konfiguracja
# ========================
MQTT_BROKER = os.getenv("MQTT_BROKER", "localhost")
MQTT_PORT = int(os.getenv("MQTT_PORT", "1883"))
MQTT_USERNAME = os.getenv("MQTT_USERNAME", "")
MQTT_PASSWORD = os.getenv("MQTT_PASSWORD", "")

# Topiki słuchania
TOPIC_ROOM1_ALL = "asbest/room1/all"
TOPIC_ROOM2_ALL = "asbest/room2/all"
TOPIC_SETTINGS = "asbest/settings"  # Ustawienia progów z dashboarda

# Topiki publikacji (komendy do ESP32)
TOPIC_ROOM1_CMD = "asbest/room1/cmd"
TOPIC_ROOM2_CMD = "asbest/room2/cmd"

# Topiki statusu decyzji (dla dashboardu)
TOPIC_ROOM1_STATUS = "asbest/room1/decision_status"
TOPIC_ROOM2_STATUS = "asbest/room2/decision_status"

SUBSCRIBE_TOPICS = [TOPIC_ROOM1_ALL, TOPIC_ROOM2_ALL, TOPIC_SETTINGS, TOPIC_ROOM1_CMD, TOPIC_ROOM2_CMD]

DATABASE = "decision_history.db"
LOCK = threading.Lock()

# ========================
# Klasa: Presence Detector (Detektor Obecności)
# ========================
# [Logika obecności jest teraz w presence_decision.py]
# Tutaj tylko używamy get_or_create_decider() do pobierania instancji


# ========================
# Klasa: Thermostat Controller
# ========================
class ThermostatController:
    """
    Kontroler temperatury - reguluje ogrzewanie i wentylację
    """
    def __init__(self):
        self.occupied_temp_min = 19.0  # °C - jeśli ktoś jest
        self.occupied_temp_max = 22.0  # °C
        self.unoccupied_temp_max = 18.0  # °C - jeśli nikogo
        
        # Wilgotność - progi dla uruchomienia wentylacji
        self.occupied_humidity_max = 70.0  # % - włącz wentylację gdy wilgotność > 70%
        self.unoccupied_humidity_max = 75.0  # % - włącz wentylację gdy wilgotność > 75%
        
        self.heating = False  # czy włączyć ogrzewanie (LED 1)
        self.ventilation = False  # czy włączyć wentylację (LED 2)
        self.would_heat = False  # czy chciałoby grzać (przed blokowaniem przez drzwi/okno)
        self.would_ventilate = False  # czy chciałoby wentylować
        self.last_decision_time = 0
        self.hysteresis = 0.5  # °C - histereza aby nie pulsować
    
    def update(self, current_temp: float, is_occupied: bool, humidity: float = None, door_open: bool = False, window_open: bool = False):
        """
        Zdecyduj o ogrzewaniu/wentylacji
        
        Args:
            current_temp: aktualna temperatura w °C
            is_occupied: czy pokój jest zajęty
            humidity: aktualna wilgotność w %
            door_open: czy drzwi otwarte
            window_open: czy okno otwarte
        """
        # Ignoruj nan
        if current_temp is not None and math.isnan(current_temp):
            return
        
        # Najpierw oblicz co byśmy chcieli (bez blokowania)
        self.would_heat = False
        self.would_ventilate = False
        
        if is_occupied:
            # Ktoś jest - utrzymuj 19-22°C
            if current_temp is not None:
                if current_temp < self.occupied_temp_min:
                    self.would_heat = True
                    self.would_ventilate = False
                elif current_temp > self.occupied_temp_max:
                    self.would_heat = False
                    self.would_ventilate = True
                else:
                    # W zakresie - wyłącz oba (ale mogą być włączone przez wilgotność)
                    self.would_heat = False
                    self.would_ventilate = False
            
            # Dodatkowy warunek: wentylacja włącz też gdy wilgotność za wysoka
            if humidity is not None and humidity > self.occupied_humidity_max:
                self.would_ventilate = True
        else:
            # Nikogo - utrzymuj <18°C
            if current_temp is not None:
                if current_temp > self.unoccupied_temp_max + self.hysteresis:
                    self.would_heat = False
                    self.would_ventilate = True
                else:
                    self.would_ventilate = False
                    self.would_heat = False
            
            # Dodatkowy warunek: wentylacja włącz też gdy wilgotność za wysoka
            if humidity is not None and humidity > self.unoccupied_humidity_max:
                self.would_ventilate = True
        
        # Teraz zastosuj faktyczną decyzję (blokuj jeśli drzwi/okno otwarte)
        if door_open or window_open:
            self.heating = False
            self.ventilation = False
        else:
            self.heating = self.would_heat
            self.ventilation = self.would_ventilate
        
        self.last_decision_time = time.time()
    
    def get_outputs(self) -> dict:
        """Zwróć stan wyjść"""
        return {
            "heating": 1 if self.heating else 0,
            "ventilation": 1 if self.ventilation else 0
        }
    
    def is_hvac_blocked(self) -> bool:
        """Sprawdź czy ogrzewanie/wentylacja byłyby włączone gdyby nie blokada"""
        return self.would_heat or self.would_ventilate


# ========================
# Klasa: Light Controller
# ========================
class LightController:
    """
    Kontroler oświetlenia - proste włącz/wyłącz na bazie obecności
    """
    def __init__(self):
        self.light_on = False
    
    def update(self, is_occupied: bool):
        """
        Zdecyduj o oświetleniu na bazie obecności
        
        Args:
            is_occupied: czy pokój jest zajęty (z presence_decision)
        """
        # Prosta logika: obecny = światło włączone, pusty = wyłączone
        self.light_on = is_occupied
    
    def get_output(self) -> int:
        """Zwróć stan oświetlenia (0 lub 1)"""
        return 1 if self.light_on else 0


# ========================
# Klasa: Decision Engine
# ========================
class DecisionEngine:
    """
    Główny engine podejmujący decyzje
    Używa centralizowanej logiki z presence_decision.py
    """
    def __init__(self, room_id: str):
        self.room_id = room_id
        self.presence_decider = get_or_create_decider(room_id)
        self.thermostat = ThermostatController()
        self.light = LightController()  # Uproszczone bez decay_time
        
        # Stan sensorów
        self.pir = 0
        self.temperature = None
        self.sound_level = 0.0
        self.humidity = None
        self.pressure = None
        self.door_open = False
        self.window_open = False
        
        # Kontrola manualna (priorytet nad auto)
        self.manual_override = {
            "heating": None,      # None = auto, 0 = manual off, 1 = manual on
            "ventilation": None,
            "light": None
        }
        
        # Decyzje
        self.last_decision = {
            "heating": 0,
            "ventilation": 0,
            "light": 0,
            "presence_confidence": 0.0,
            "is_occupied": False,
            "timestamp": None
        }
    
    def set_manual_override(self, device: str, value):
        """Ustaw override manualny dla urządzenia"""
        if device in self.manual_override:
            self.manual_override[device] = value
            logger.info(f"[{self.room_id}] Manual override: {device} = {value}")
    
    def clear_manual_override(self, device: str):
        """Wyczyść override dla urządzenia (powrót do auto)"""
        if device in self.manual_override:
            self.manual_override[device] = None
            logger.info(f"[{self.room_id}] Auto mode: {device}")
    
    def update_sensors(self, io_data: dict, bme_data: dict, audio_data: dict):
        """Zaktualizuj stan sensorów z pakietu MQTT."""
        # Aktualizuj surowe sensory
        self.pir = int(io_data.get("pir", self.pir or 0))
        self.temperature = bme_data.get("temp_c", self.temperature)
        self.humidity = bme_data.get("hum_rh", self.humidity)
        self.pressure = bme_data.get("press_hpa", self.pressure)
        
        # Drzwi i okno: limit1=1 znaczy zamknięte, 0=otwarte (pullup)
        self.door_open = io_data.get("limit1", 1) == 0
        self.window_open = io_data.get("limit2", 1) == 0
        
        # Poziom dźwięku: preferuj flagę sound (0/1), w razie braku użyj level/dbfs
        sound_flag = None
        if isinstance(audio_data, dict):
            sound_flag = audio_data.get("sound")
            if sound_flag is None:
                sound_flag = audio_data.get("level") or audio_data.get("dbfs")
        if sound_flag is None and isinstance(io_data, dict):
            sound_flag = io_data.get("sound")
        self.sound_level = float(sound_flag) if sound_flag is not None else 0.0
        
        # Karmimy detektor obecności najnowszymi wartościami
        self.presence_decider.update(self.pir, self.sound_level)
        
        # Aktualizujemy kontrolery auto, ale bez nadpisywania override
        if self.temperature is not None:
            self.thermostat.update(self.temperature, self.presence_decider.is_occupied, self.humidity,
                                 self.door_open, self.window_open)
        self.light.update(self.presence_decider.is_occupied)

    def make_decision(self):
        """
        Główna logika podejmowania decyzji (stosuje manual override jeśli ustawione)
        """
        # Nie aktualizujemy ponownie decidera, zakładamy że update_sensors został wywołany tuż przed
        is_occupied = self.presence_decider.is_occupied
        
        # Regulacja temperatury na bazie ostatniego odczytu
        if self.temperature is not None:
            self.thermostat.update(self.temperature, is_occupied, self.humidity,
                                 self.door_open, self.window_open)
        
        # Regulacja oświetlenia - prosty: obecny = ON, pusty = OFF
        self.light.update(is_occupied)
        
        # Auto decyzje
        auto_outputs = self.thermostat.get_outputs()
        heating_auto = auto_outputs["heating"]
        ventilation_auto = auto_outputs["ventilation"]
        light_auto = self.light.get_output()
        
        # Manual override ma priorytet
        heating = self.manual_override["heating"] if self.manual_override["heating"] is not None else heating_auto
        ventilation = self.manual_override["ventilation"] if self.manual_override["ventilation"] is not None else ventilation_auto
        light = self.manual_override["light"] if self.manual_override["light"] is not None else light_auto
        
        self.last_decision = {
            "heating": heating,
            "ventilation": ventilation,
            "light": light,
            "presence_confidence": self.presence_decider.confidence,
            "is_occupied": is_occupied,
            "pir": self.pir,
            "sound": self.sound_level,
            "temperature": self.temperature,
            "humidity": self.humidity,
            "pressure": self.pressure,
            "door_open": self.door_open,
            "window_open": self.window_open,
            "hvac_blocked": self.thermostat.is_hvac_blocked(),
            "timestamp": datetime.now().isoformat()
        }
        
        return self.last_decision
    
    def get_mqtt_command(self) -> dict:
        """Zwróć komendę do wysłania przez MQTT do ESP32"""
        return {
            "heating": self.last_decision.get("heating", 0),
            "ventilation": self.last_decision.get("ventilation", 0),
            "light": self.last_decision.get("light", 0),
            "sequence": int(time.time())
        }
# Baza danych
# ========================
def init_database():
    """Inicjalizuj bazę do historii decyzji"""
    conn = sqlite3.connect(DATABASE)
    cursor = conn.cursor()
    
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS decisions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            timestamp DATETIME DEFAULT CURRENT_TIMESTAMP,
            room_id TEXT,
            pir INTEGER,
            temperature REAL,
            humidity REAL,
            presence_confidence REAL,
            is_occupied INTEGER,
            heating INTEGER,
            ventilation INTEGER,
            light INTEGER
        )
    """)
    
    conn.commit()
    conn.close()

def save_decision(room_id: str, decision: dict):
    """Zapisz decyzję do bazy"""
    with LOCK:
        conn = sqlite3.connect(DATABASE)
        cursor = conn.cursor()
        
        cursor.execute("""
            INSERT INTO decisions 
            (room_id, pir, temperature, humidity, presence_confidence, is_occupied, heating, ventilation, light)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            room_id,
            decision.get("pir"),
            decision.get("temperature"),
            decision.get("humidity"),
            decision.get("presence_confidence"),
            1 if decision.get("is_occupied") else 0,
            decision.get("heating"),
            decision.get("ventilation"),
            decision.get("light")
        ))
        
        conn.commit()
        conn.close()


# ========================
# MQTT
# ========================
class MQTTManager:
    def __init__(self):
        self.client = mqtt_client.Client()
        self.connected = False
        self.engines = {
            "room1": DecisionEngine("room1"),
            "room2": DecisionEngine("room2")
        }
        self.update_lock = threading.Lock()
        self.last_publish_time = {}  # aby nie spam'ować
        
        # Załaduj ustawienia progów z pliku
        self.load_settings()
        
        self.client.on_connect = self.on_connect
        self.client.on_message = self.on_message
        self.client.on_disconnect = self.on_disconnect
    
    def load_settings(self):
        """Załaduj ustawienia progów z pliku"""
        try:
            with open('hvac_settings.json', 'r') as f:
                settings = json.load(f)
                logger.info(f"✓ Załadowano ustawienia: {settings}")
                
                # Zastosuj do wszystkich thermostatów
                for engine in self.engines.values():
                    engine.thermostat.occupied_temp_min = settings.get("heating_temp_occupied_min", 19.0)
                    engine.thermostat.occupied_temp_max = settings.get("ventilation_temp_occupied_max", 22.0)
                    engine.thermostat.unoccupied_temp_max = settings.get("ventilation_temp_unoccupied", 18.0)
                    engine.thermostat.occupied_humidity_max = settings.get("ventilation_humidity_occupied", 70.0)
                    engine.thermostat.unoccupied_humidity_max = settings.get("ventilation_humidity_unoccupied", 75.0)
        except FileNotFoundError:
            logger.info("Brak pliku ustawień, używam domyślnych")
        except Exception as e:
            logger.error(f"Błąd wczytywania ustawień: {e}")
        self.client.on_disconnect = self.on_disconnect
    
    def connect(self):
        """Połącz się z brokerem"""
        if MQTT_USERNAME and MQTT_PASSWORD:
            self.client.username_pw_set(MQTT_USERNAME, MQTT_PASSWORD)
        
        try:
            logger.info(f"Łączenie z brokerem MQTT: {MQTT_BROKER}:{MQTT_PORT}")
            self.client.connect(MQTT_BROKER, MQTT_PORT, keepalive=60)
            self.client.loop_start()
        except Exception as e:
            logger.error(f"Błąd połączenia MQTT: {e}")
    
    def on_connect(self, client, userdata, flags, rc):
        """Callback połączenia"""
        if rc == 0:
            logger.info("✓ Połączono z brokerem MQTT")
            self.connected = True
            for topic in SUBSCRIBE_TOPICS:
                client.subscribe(topic)
                logger.info(f"  ➜ Subskrybowano: {topic}")
        else:
            logger.error(f"✗ Błąd połączenia. Kod: {rc}")
            self.connected = False
    
    def on_message(self, client, userdata, msg):
        """Callback wiadomości"""
        try:
            topic = msg.topic
            payload = msg.payload.decode()
            
            # Parsuj JSON
            data = json.loads(payload)
            
            # 1. Obsługa ustawień progów
            if topic == TOPIC_SETTINGS:
                logger.info(f"⚙️  Otrzymano ustawienia: {data}")
                for engine in self.engines.values():
                    engine.thermostat.occupied_temp_min = data.get("heating_temp_occupied_min", 19.0)
                    engine.thermostat.occupied_temp_max = data.get("ventilation_temp_occupied_max", 22.0)
                    engine.thermostat.unoccupied_temp_max = data.get("ventilation_temp_unoccupied", 18.0)
                    engine.thermostat.occupied_humidity_max = data.get("ventilation_humidity_occupied", 70.0)
                    engine.thermostat.unoccupied_humidity_max = data.get("ventilation_humidity_unoccupied", 75.0)
                # Zapisz do pliku
                with open('hvac_settings.json', 'w') as f:
                    json.dump(data, f)
                return
            
            # 2. Obsługa komend manualnych (priorytet nad auto)
            if "/cmd" in topic:
                room_id = "room1" if "room1" in topic else "room2" if "room2" in topic else None
                if room_id and room_id in self.engines:
                    engine = self.engines[room_id]
                    mode = data.get("mode")
                    device = data.get("device")
                    
                    if mode and device:
                        if mode == "manual_on":
                            engine.set_manual_override(device, 1)
                        elif mode == "manual_off":
                            engine.set_manual_override(device, 0)
                        elif mode == "auto":
                            engine.clear_manual_override(device)
                        
                        # Wymuś nową decyzję i publikuj
                        decision = engine.make_decision()
                        cmd_topic = TOPIC_ROOM1_CMD if room_id == "room1" else TOPIC_ROOM2_CMD
                        self._publish_command(cmd_topic, engine.get_mqtt_command())
                return
            
            # 3. Określ pokój dla danych sensorów
            room_id = None
            cmd_topic = None
            if "room1" in topic:
                room_id = "room1"
                cmd_topic = TOPIC_ROOM1_CMD
            elif "room2" in topic:
                room_id = "room2"
                cmd_topic = TOPIC_ROOM2_CMD
            
            if not room_id or room_id not in self.engines:
                return
            
            # 4. Update engine'a danymi z sensorów
            with self.update_lock:
                engine = self.engines[room_id]
                
                # Rozpakuj dane
                io_data = data.get("io", {})
                bme_data = data.get("bme", {})
                audio_data = data.get("audio", {})
                
                engine.update_sensors(io_data, bme_data, audio_data)
                
                # Podjęcie decyzji
                decision = engine.make_decision()
                
                # Loguj decyzję
                logger.info(
                    f"🤖 [{room_id}] PIR={decision['pir']} | "
                    f"T={decision.get('temperature', 'N/A')}°C | "
                    f"Pewność={decision['presence_confidence']:.2f} | "
                    f"Zajęte={'TAK' if decision['is_occupied'] else 'NIE'} | "
                    f"H={decision['heating']} V={decision['ventilation']} L={decision['light']}"
                )
                
                # Zapisz do bazy
                save_decision(room_id, decision)
                
                # Wyślij komendę do ESP32
                self._publish_command(cmd_topic, engine.get_mqtt_command())
                
                # Wyślij status decyzji do dashboardu
                status_topic = TOPIC_ROOM1_STATUS if room_id == "room1" else TOPIC_ROOM2_STATUS
                status_payload = {
                    "hvac_blocked": decision.get("hvac_blocked", False),
                    "door_open": decision.get("door_open", False),
                    "window_open": decision.get("window_open", False),
                    "timestamp": decision.get("timestamp")
                }
                self._publish_status(status_topic, status_payload)
        
        except json.JSONDecodeError as e:
            logger.warning(f"Błąd parsowania JSON: {e}")
        except Exception as e:
            logger.error(f"Błąd przetwarzania wiadomości: {e}")
    
    def _publish_command(self, topic: str, command: dict):
        """Wyślij komendę do ESP32"""
        # Nie spam'uj - max co 0.5 sekundy na topik
        now = time.time()
        if topic in self.last_publish_time:
            if now - self.last_publish_time[topic] < 0.5:
                return
        
        try:
            payload = json.dumps(command)
            self.client.publish(topic, payload)
            self.last_publish_time[topic] = now
            logger.debug(f"📤 Wysłano do {topic}: {payload}")
        except Exception as e:
            logger.error(f"Błąd wysyłania komendy: {e}")
    
    def _publish_status(self, topic: str, status: dict):
        """Wyślij status decyzji do dashboardu"""
        try:
            payload = json.dumps(status)
            self.client.publish(topic, payload)
            logger.debug(f"📊 Status do {topic}: {payload}")
        except Exception as e:
            logger.error(f"Błąd wysyłania statusu: {e}")
    
    def on_disconnect(self, client, userdata, rc):
        """Callback rozłączenia"""
        if rc != 0:
            logger.warning(f"⚠️  Nieoczekiwane rozłączenie. Kod: {rc}")
        self.connected = False
    
    def stop(self):
        """Zatrzymaj MQTT"""
        self.client.loop_stop()
        self.client.disconnect()


# ========================
# Main
# ========================
def main():
    logger.info("=" * 60)
    logger.info("Decision Engine - Kontekstowy Bandyta (RL)")
    logger.info("=" * 60)
    
    # Inicjalizuj bazę
    init_database()
    
    # Uruchom MQTT
    mqtt_mgr = MQTTManager()
    mqtt_mgr.connect()
    
    try:
        # Czekaj na sygnały
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        logger.info("\n✓ Zatrzymywanie...")
        mqtt_mgr.stop()
        logger.info("✓ Decision Engine zatrzymany")


if __name__ == "__main__":
    main()
