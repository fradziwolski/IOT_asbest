import sqlite3
import json
import threading
import time
from datetime import datetime, timezone, timedelta
from flask import Flask, render_template, jsonify, request
from paho.mqtt import client as mqtt_client
from dotenv import load_dotenv
import os

# Import centralizowanej logiki decyzji o obecności
from presence_decision import get_or_create_decider

load_dotenv()

# ========================
# Konfiguracja
# ========================
MQTT_BROKER = os.getenv("MQTT_BROKER", "localhost")
MQTT_PORT = int(os.getenv("MQTT_PORT", "1883"))
MQTT_USERNAME = os.getenv("MQTT_USERNAME", "")
MQTT_PASSWORD = os.getenv("MQTT_PASSWORD", "")
MQTT_TOPIC = os.getenv("MQTT_TOPIC", "asbest/#")

# Dodatkowe topiki z decision_engine
DECISION_STATUS_TOPICS = [
    "asbest/room1/decision_status",
    "asbest/room2/decision_status"
]

# Topic mappings - topiki z ESP32
TOPICS = {
    "bme_temp": os.getenv("TOPIC_TEMP", "asbest/room1/bme"),
    "audio_rms": os.getenv("TOPIC_AUDIO", "asbest/room1/audio"),
    "io_status": os.getenv("TOPIC_IO", "asbest/room1/io"),
    "all_data": os.getenv("TOPIC_ALL", "asbest/room1/all"),
}

DATABASE = "sensor_data.db"
LOCK = threading.Lock()

# ========================
# Baza danych
# ========================
def init_database():
    """Inicjalizacja bazy danych"""
    conn = sqlite3.connect(DATABASE)
    cursor = conn.cursor()
    
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS sensor_data (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            timestamp DATETIME DEFAULT CURRENT_TIMESTAMP,
            temperature REAL,
            pressure REAL,
            humidity REAL,
            presence INTEGER
        )
    """)
    
    conn.commit()
    conn.close()

def save_sensor_data(temp=None, pressure=None, humidity=None, presence=None):
    """Zapisz dane sensora do bazy danych"""
    with LOCK:
        conn = sqlite3.connect(DATABASE)
        cursor = conn.cursor()
        
        cursor.execute("""
            INSERT INTO sensor_data (temperature, pressure, humidity, presence)
            VALUES (?, ?, ?, ?)
        """, (temp, pressure, humidity, presence))
        
        conn.commit()
        conn.close()

def get_latest_data():
    """Pobierz ostatnie odczyt"""
    with LOCK:
        conn = sqlite3.connect(DATABASE)
        cursor = conn.cursor()
        
        cursor.execute("""
            SELECT temperature, pressure, humidity, presence, timestamp
            FROM sensor_data
            ORDER BY timestamp DESC
            LIMIT 1
        """)
        
        row = cursor.fetchone()
        conn.close()
        
        if row:
            return {
                "temperature": row[0],
                "pressure": row[1],
                "humidity": row[2],
                "presence": bool(row[3]) if row[3] is not None else None,
                "timestamp": row[4]
            }
        return None

def get_history_data(hours=24):
    """Pobierz dane historyczne"""
    with LOCK:
        conn = sqlite3.connect(DATABASE)
        cursor = conn.cursor()
        
        cursor.execute(f"""
            SELECT timestamp, temperature, pressure, humidity, presence
            FROM sensor_data
            WHERE timestamp > datetime('now', '-{hours} hours')
            ORDER BY timestamp ASC
        """)
        
        rows = cursor.fetchall()
        conn.close()
        
        return [
            {
                "timestamp": row[0],
                "temperature": row[1],
                "pressure": row[2],
                "humidity": row[3],
                "presence": bool(row[4]) if row[4] is not None else None
            }
            for row in rows
        ]

# ========================
# MQTT
# ========================
class MQTTClient:
    def __init__(self):
        self.client = mqtt_client.Client()
        self.connected = False
        self.current_data = {
            "room1": {
                "temperature": None,
                "pressure": None,
                "humidity": None,
                "presence": None,
                "door": None,
                "window": None,
                "sound": None,
                "hvac_blocked": False,
                "heating": 0,
                "ventilation": 0,
                "light": 0,
                "timestamp": None
            },
            "room2": {
                "temperature": None,
                "pressure": None,
                "humidity": None,
                "presence": None,
                "door": None,
                "window": None,
                "sound": None,
                "hvac_blocked": False,
                "heating": 0,
                "ventilation": 0,
                "light": 0,
                "timestamp": None
            }
        }
        # Historia - już nie potrzebna, ale zostawiamy dla przyszłych rozszerzeń
        self.history = {
            "room1": {},
            "room2": {}
        }
        
    def calculate_presence_confidence(self, room, data):
        """
        Oblicz pewność obecności na podstawie centralizowanej logiki
        (presence_decision.py)
        
        Logika: PIR 80% + Dźwięk 20% z uśrednianiem historii
        """
        # Pobierz decider dla pokoju
        decider = get_or_create_decider(room)
        
        # Aktualizuj sensory - obsługuj None
        pir_value = data.get("presence")
        sound_value = data.get("sound")
        
        # Jeśli brak danych, nie aktualizuj
        if pir_value is None or sound_value is None:
            return decider.get_diagnostics()
        
        # Aktualizuj z danymi
        decider.update(int(pir_value), float(sound_value))
        
        # Zwróć diagnostykę
        return decider.get_diagnostics()
        
    def connect_mqtt(self):
        """Połącz się z brokerem MQTT"""
        self.client.on_connect = self.on_connect
        self.client.on_message = self.on_message
        self.client.on_disconnect = self.on_disconnect
        
        if MQTT_USERNAME and MQTT_PASSWORD:
            self.client.username_pw_set(MQTT_USERNAME, MQTT_PASSWORD)
        
        try:
            self.client.connect(MQTT_BROKER, MQTT_PORT, keepalive=60)
            self.client.loop_start()
        except Exception as e:
            print(f"Błąd połączenia MQTT: {e}")
    
    def on_connect(self, client, userdata, flags, rc):
        """Callback podłączenia"""
        if rc == 0:
            print("✓ Połączono z brokerem MQTT")
            self.connected = True
            client.subscribe(MQTT_TOPIC)
        else:
            print(f"✗ Błąd połączenia. Kod: {rc}")
            self.connected = False
    
    def on_message(self, client, userdata, msg):
        """Callback wiadomości"""
        try:
            topic = msg.topic
            payload = msg.payload.decode()
            
            print(f"📨 [{topic}] {payload}")
            
            # Określ pokój na podstawie topica
            room = None
            if "room1" in topic:
                room = "room1"
            elif "room2" in topic:
                room = "room2"
            
            if not room:
                return
            
            # Parsuj JSON z ESP32
            try:
                data = json.loads(payload)
                
                # Obsługa statusu decyzji z decision_engine
                if "/decision_status" in topic:
                    self.current_data[room]["hvac_blocked"] = data.get("hvac_blocked", False)
                    print(f"📊 {room} Decision Status: hvac_blocked={data.get('hvac_blocked')}")
                    return
                
                # Obsługa komend z decision_engine (zawierają stany HVAC)
                if "/cmd" in topic:
                    # Wyciągnij stany heating, ventilation, light
                    if "heating" in data:
                        self.current_data[room]["heating"] = data.get("heating", 0)
                    if "ventilation" in data:
                        self.current_data[room]["ventilation"] = data.get("ventilation", 0)
                    if "light" in data:
                        self.current_data[room]["light"] = data.get("light", 0)
                    if "hvac_blocked" in data:
                        self.current_data[room]["hvac_blocked"] = data.get("hvac_blocked", False)
                    print(f"📊 {room} CMD: H={data.get('heating')} V={data.get('ventilation')} L={data.get('light')}")
                    return
                
                # Obsługuj różne topiki
                if "/bme" in topic and "temp_c" in data:
                    temp = data.get("temp_c")
                    hum = data.get("hum_rh")
                    press = data.get("press_hpa")
                    
                    # Sprawdź czy wartości są nan lub None
                    import math
                    if temp is not None and (isinstance(temp, str) or (isinstance(temp, float) and math.isnan(temp))):
                        temp = None
                    if hum is not None and (isinstance(hum, str) or (isinstance(hum, float) and math.isnan(hum))):
                        hum = None
                    if press is not None and (isinstance(press, str) or (isinstance(press, float) and math.isnan(press))):
                        press = None
                    
                    self.current_data[room]["temperature"] = temp
                    self.current_data[room]["humidity"] = hum
                    self.current_data[room]["pressure"] = press
                    print(f"📊 {room} BME280: T={temp}°C, RH={hum}%, P={press}hPa")
                
                elif "/io" in topic:
                    self.current_data[room]["presence"] = data.get("pir")
                    self.current_data[room]["door"] = data.get("limit1")
                    self.current_data[room]["window"] = data.get("limit2")
                    # io payloads may not include sound; leave previous value if absent
                    if "sound" in data:
                        self.current_data[room]["sound"] = data.get("sound")
                    print(f"📊 {room} IO: PIR={data.get('pir')}, LIMIT1={data.get('limit1')}, LIMIT2={data.get('limit2')}")
                
                elif "/audio" in topic:
                    # Audio topics carry sound flag; capture for presence logic
                    if "sound" in data:
                        self.current_data[room]["sound"] = data.get("sound")
                    print(f"📊 {room} Audio: RMS={data.get('rms')}, dBFS={data.get('dbfs')}, OK={data.get('ok')}")
                
                elif "/all" in topic:
                    if "bme" in data:
                        bme = data["bme"]
                        temp = bme.get("temp_c")
                        hum = bme.get("hum_rh")
                        press = bme.get("press_hpa")
                        
                        # Sprawdź czy wartości są nan
                        import math
                        if temp is not None and (isinstance(temp, str) or (isinstance(temp, float) and math.isnan(temp))):
                            temp = None
                        if hum is not None and (isinstance(hum, str) or (isinstance(hum, float) and math.isnan(hum))):
                            hum = None
                        if press is not None and (isinstance(press, str) or (isinstance(press, float) and math.isnan(press))):
                            press = None
                        
                        self.current_data[room]["temperature"] = temp
                        self.current_data[room]["humidity"] = hum
                        self.current_data[room]["pressure"] = press
                    
                    if "io" in data:
                        io = data["io"]
                        self.current_data[room]["presence"] = io.get("pir")
                        self.current_data[room]["door"] = io.get("limit1")
                        self.current_data[room]["window"] = io.get("limit2")
                        self.current_data[room]["sound"] = io.get("sound")
                    
                    if "audio" in data:
                        audio = data["audio"]
                        if "sound" in audio:
                            self.current_data[room]["sound"] = audio.get("sound")
                    
                    print(f"📊 {room} ALL: Device={data.get('device')}, Seq={data.get('seq')}")
                
                # Timestamp w warszawskiej strefie czasowej (CET/CEST - UTC+1/+2)
                warsaw_tz = timezone(timedelta(hours=1))
                self.current_data[room]["timestamp"] = datetime.now(warsaw_tz).isoformat()
                
            except json.JSONDecodeError:
                print(f"⚠️  Nie potrafiłem parsować JSON: {payload}")
        except Exception as e:
            print(f"❌ Błąd przetwarzania wiadomości: {e}")
    
    def on_disconnect(self, client, userdata, rc):
        """Callback rozłączenia"""
        self.connected = False
        if rc != 0:
            print(f"✗ Nieoczekiwane rozłączenie. Kod: {rc}")

# ========================
# Flask aplikacja
# ========================
app = Flask(__name__, template_folder='templates')
mqtt = MQTTClient()

@app.route('/')
def index():
    """Strona główna"""
    return render_template('index.html')

@app.route('/api/current')
def api_current():
    """API: aktualne dane z obliczoną decyzją bandyty"""
    response = {
        "room1": mqtt.current_data.get("room1", {}),
        "room2": mqtt.current_data.get("room2", {})
    }
    
    # Dodaj decyzję bandyty dla każdego pokoju
    for room in ["room1", "room2"]:
        room_data = mqtt.current_data.get(room, {})
        if room_data:
            # Oblicz decyzję bandyty
            diagnostics = mqtt.calculate_presence_confidence(room, room_data)
            # Dodaj final_decision do danych pokoju
            response[room]["presence_decision"] = diagnostics.get("final_decision", False)
            response[room]["confidence"] = diagnostics.get("combined_score", 0.0)
            # Dodaj info o blokowaniu HVAC przez otwarte drzwi/okno
            response[room]["hvac_blocked"] = room_data.get("hvac_blocked", False)
    
    return jsonify(response)

@app.route('/api/history')
def api_history():
    """API: dane historyczne"""
    hours = int(request.args.get('hours', 24))
    data = get_history_data(hours)
    return jsonify(data)

@app.route('/api/status')
def api_status():
    """API: status połączenia"""
    return jsonify({
        "mqtt_connected": mqtt.connected,
        "broker": MQTT_BROKER,
        "port": MQTT_PORT
    })

@app.route('/api/debug')
def api_debug():
    """API: dane do debugowania - informacje MQTT i decyzje"""
    # Oblicz confidence dla każdego pokoju
    room1_confidence = mqtt.calculate_presence_confidence("room1", mqtt.current_data.get("room1", {}))
    room2_confidence = mqtt.calculate_presence_confidence("room2", mqtt.current_data.get("room2", {}))
    
    return jsonify({
        "mqtt": {
            "connected": mqtt.connected,
            "broker": MQTT_BROKER,
            "port": MQTT_PORT,
            "last_update": datetime.now().isoformat()
        },
        "rooms_data": mqtt.current_data,
        "presence_diagnostics": {
            "room1": room1_confidence,
            "room2": room2_confidence
        }
    })

@app.route('/api/control', methods=['POST'])
def api_control():
    """API: sterowanie manualne urządzeniami"""
    data = request.get_json()
    room = data.get('room')  # room1 / room2
    device = data.get('device')  # heating / ventilation / light
    mode = data.get('mode')  # manual_on / manual_off / auto
    
    print(f"📋 Control request: room={room}, device={device}, mode={mode}")
    
    if not room or not device or not mode:
        return jsonify({"status": "error", "message": "Missing parameters"}), 400
    
    # Mapowanie topików
    topic_map = {
        "room1": "asbest/room1/cmd",
        "room2": "asbest/room2/cmd"
    }
    
    topic = topic_map.get(room)
    if not topic:
        return jsonify({"status": "error", "message": "Invalid room"}), 400
    
    # Przygotuj komendę
    command = {
        "mode": mode,
        "device": device,
        "sequence": int(time.time())
    }
    
    # Jeśli manual, ustaw konkretną wartość
    if mode == "manual_on":
        command[device] = 1
    elif mode == "manual_off":
        command[device] = 0
    # Jeśli auto - decision_engine sam zdecyduje
    
    # Wyślij przez MQTT
    try:
        if not mqtt.connected:
            print(f"⚠️  MQTT nie podłączony, próbuję opublikować i tak...")
        
        result = mqtt.client.publish(topic, json.dumps(command))
        
        if result.rc == mqtt_client.MQTT_ERR_SUCCESS:
            print(f"✅ Control published: {room}/{device} -> {mode}")
            print(f"   Payload: {command}")
            return jsonify({"status": "ok", "command": command})
        else:
            error_msg = mqtt_client.error_string(result.rc)
            print(f"❌ Publish failed: {error_msg}")
            return jsonify({"status": "error", "message": f"MQTT publish failed: {error_msg}"}), 500
    except Exception as e:
        print(f"❌ Exception: {e}")
        return jsonify({"status": "error", "message": str(e)}), 500

@app.route('/api/settings', methods=['POST', 'GET'])
def api_settings():
    """API: ustawienia progów dla trybu AUTO"""
    if request.method == 'POST':
        settings = request.get_json()
        
        # Zapisz ustawienia do pliku
        try:
            with open('hvac_settings.json', 'w') as f:
                json.dump(settings, f)
            
            print(f"⚙️  Ustawienia zapisane: {settings}")
            
            # Prześlij do decision_engine przez MQTT (opcjonalnie)
            mqtt.client.publish("asbest/settings", json.dumps(settings))
            
            return jsonify({"status": "ok"})
        except Exception as e:
            return jsonify({"status": "error", "message": str(e)}), 500
    
    else:  # GET
        try:
            with open('hvac_settings.json', 'r') as f:
                settings = json.load(f)
            return jsonify(settings)
        except FileNotFoundError:
            # Domyślne ustawienia
            default_settings = {
                "heating_temp_occupied_min": 19.0,
                "ventilation_temp_occupied_max": 22.0,
                "ventilation_humidity_occupied": 70,
                "ventilation_temp_unoccupied": 18.0,
                "ventilation_humidity_unoccupied": 75
            }
            return jsonify(default_settings)

if __name__ == '__main__':
    init_database()
    mqtt.connect_mqtt()
    app.run(host='0.0.0.0', port=5000, debug=False)
