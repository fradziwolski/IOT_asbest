#include <WiFi.h>
#include <PubSubClient.h>
#include <Wire.h>
#include <Adafruit_BME280.h>
#include <driver/i2s.h>

// ===========================
// PINY (Twoje podpięcie)
// ===========================
#define PIN_BME_SDA   D4
#define PIN_BME_SCL   D5

#define PIN_I2S_BCLK  D3   // BCLK
#define PIN_I2S_DOUT  D2   // DOUT (data from mic)
#define PIN_I2S_LRCLK D1   // LRCLK/WS

// ===== Parametry detekcji audio =====
static const int SAMPLE_COUNT = 200;      // liczba probek na decyzje
static const int SOUND_THRESHOLD = 800;   // im wieksza tym mniej wrazliwe
static const int STABLE_COUNT = 3;        // ile kolejnych decyzji potwierdza stan

#define PIN_PIR       D6
#define PIN_LIMIT1    D9
#define PIN_LIMIT2    D10

// WYJŚCIA (Diody LED / Wyjścia dla urządzeń)
#define PIN_LED_HEATING    D7   // LED 1: Ogrzewanie
#define PIN_LED_VENTILATION D8  // LED 2: Wentylacja  
#define PIN_LED_LIGHT      D0  // LED 3: Oświetlenie

// ===========================
// WIFI (RPi hotspot)
// ===========================
// Poprzednia sieć (zakomentowana):
 const char* WIFI_SSID = "ASBEST_NET";
 const char* WIFI_PASS = "asbest123";

// Tymczasowa sieć do testowania:
//const char* WIFI_SSID = "Automatyk";
//const char* WIFI_PASS = "wifi_pass";

// MQTT broker na RPi
const char* MQTT_HOST = "10.42.0.1";
//const char* MQTT_HOST = "192.168.0.163";
const uint16_t MQTT_PORT = 1883;

// jeśli nie używasz loginu/hasła w mosquitto -> zostaw nullptr
const char* MQTT_USER = nullptr;
const char* MQTT_PASS = nullptr;

// ===========================
// MQTT TOPIKI
// ===========================
const char* DEVICE_ID   = "xiao_s3_room1";
const char* TOPIC_BME   = "asbest/room1/bme";
const char* TOPIC_IO    = "asbest/room1/io";
const char* TOPIC_AUDIO = "asbest/room1/audio";
const char* TOPIC_ALL   = "asbest/room1/all";
const char* TOPIC_STATUS= "asbest/room1/status";
const char* TOPIC_HELLO = "asbest/room1/hello";
const char* TOPIC_CMD   = "asbest/room1/cmd";  // Komendy z Decision Engine

// ===========================
// OKRESY
// ===========================
const uint32_t PUB_BME_MS    = 2000;
const uint32_t PUB_IO_MS     = 200;
const uint32_t PUB_AUDIO_MS  = 1000;
const uint32_t PUB_ALL_MS    = 2000;

const uint32_t SERIAL_STATUS_MS = 5000;  // co 5 sekund

// MQTT
const int MQTT_KEEPALIVE_SEC = 60;  // 60 sekund
const unsigned long WIFI_TIMEOUT = 20000;  // 20 sekund
const unsigned long MQTT_RETRY_DELAY = 2000;  // 2 sekundy między próbami
// BME init retry
const uint32_t BME_INIT_RETRY_MS = 5000;  // ponawiaj próbę co 5s

// ===========================
// OBIEKTY
// ===========================
WiFiClient wifiClient;
PubSubClient mqtt(wifiClient);
Adafruit_BME280 bme;
// Alternatywny kontroler I2C (ESP32-S3 posiada dwa kontrolery I2C)
static TwoWire I2C_ALT(1);

// ===========================
// I2S
// ===========================
static const i2s_port_t I2S_PORT = I2S_NUM_0;

// ===========================
// STAN
// ===========================
struct {
  float tempC = NAN, humRH = NAN, presshPa = NAN;
  int pir = 0;
  int limit1 = 0, limit2 = 0; // 1 = wciśnięta (zwarte do GND), 0 = puszczona
  uint32_t audioLevel = 0;
  bool soundDetected = false;
  bool micOk = false;
  bool bmeOk = false;
  uint32_t seq = 0;
  // Wyjścia sterowane z Decision Engine
  int heating = 0;      // LED 1
  int ventilation = 0;  // LED 2
  int light = 0;        // LED 3
} data;

uint32_t tBme=0, tIo=0, tAudio=0, tAll=0, tSerial=0;
uint32_t tBmeInit=0;

// ===========================
// FORWARD DECLARATIONS
// ===========================
void onMqttMessage(char* topic, byte* payload, unsigned int length);

// ===========================
// HELPERS
// ===========================
String ipToString(IPAddress ip) {
  return String(ip[0]) + "." + String(ip[1]) + "." + String(ip[2]) + "." + String(ip[3]);
}

void logLine(const char* msg) {
  Serial.println(msg);
  Serial.flush();
}

bool mqttPublish(const char* topic, const String& payload, bool retain=false) {
  if (!mqtt.connected()) {
    Serial.println("[MQTT] Cannot publish - not connected");
    return false;
  }
  
  bool success = mqtt.publish(topic, payload.c_str(), retain);
  
  if (!success) {
    Serial.printf("[MQTT] Publish FAILED to topic: %s\n", topic);
    Serial.printf("[MQTT] Payload length: %d bytes\n", payload.length());
  }
  
  return success;
}

// ===========================
// WIFI / MQTT CONNECT
// ===========================
void connectWiFi() {
  if (WiFi.status() == WL_CONNECTED) {
    return;
  }

  Serial.printf("[WIFI] Connecting to: %s\n", WIFI_SSID);
  WiFi.mode(WIFI_STA);
  WiFi.disconnect(true);  // Wyczyść poprzednie połączenia
  delay(500);
  
  // Skanuj dostępne sieci
  Serial.println("[WIFI] Scanning available networks...");
  int n = WiFi.scanNetworks();
  Serial.printf("[WIFI] Found %d networks:\n", n);
  for (int i = 0; i < n; i++) {
    Serial.printf("  [%d] SSID: %s | RSSI: %d dBm | CH: %d\n", 
                  i, WiFi.SSID(i).c_str(), WiFi.RSSI(i), WiFi.channel(i));
  }
  Serial.println();
  
  Serial.printf("[WIFI] Attempting connection with SSID: %s | Channel: 1\n", WIFI_SSID);
  WiFi.begin(WIFI_SSID, WIFI_PASS, 1);  // Kanał 1 jak w skanowaniu

  uint32_t start = millis();
  int dots = 0;
  while (WiFi.status() != WL_CONNECTED && millis() - start < WIFI_TIMEOUT) {
    delay(250);
    Serial.print(".");
    dots++;
    if (dots % 40 == 0) Serial.println();
  }
  Serial.println();

  if (WiFi.status() == WL_CONNECTED) {
    Serial.printf("[WIFI] ✓ Connected!\n");
    Serial.printf("[WIFI] IP: %s\n", ipToString(WiFi.localIP()).c_str());
    Serial.printf("[WIFI] RSSI: %d dBm\n", WiFi.RSSI());
    Serial.printf("[WIFI] Gateway: %s\n", ipToString(WiFi.gatewayIP()).c_str());
  } else {
    Serial.printf("[WIFI] ✗ Connection FAILED (timeout after %lu ms)\n", WIFI_TIMEOUT);
    
    // Diagnoza problemu
    wl_status_t status = WiFi.status();
    Serial.printf("[WIFI] Status code: %d ", status);
    switch(status) {
      case WL_CONNECTED:      Serial.println("(Connected)"); break;
      case WL_NO_SSID_AVAIL:  Serial.println("(SSID not found)"); break;
      case WL_CONNECT_FAILED: Serial.println("(Connection failed - wrong password?)"); break;
      case WL_DISCONNECTED:   Serial.println("(Disconnected)"); break;
      default:                Serial.println("(Unknown)"); break;
    }
    
    Serial.println("[WIFI] Check SSID/password and hotspot availability");
  }
}

void connectMQTT() {
  if (mqtt.connected()) {
    return;
  }
  
  // Sprawdź WiFi przed próbą MQTT
  if (WiFi.status() != WL_CONNECTED) {
    logLine("[MQTT] Cannot connect - WiFi not available");
    return;
  }

  Serial.printf("[MQTT] Connecting to broker: %s:%d\n", MQTT_HOST, MQTT_PORT);
  
  // Generuj unikalne ID klienta
  String clientId = String(DEVICE_ID) + "-" + String((uint32_t)ESP.getEfuseMac(), HEX);
  Serial.printf("[MQTT] Client ID: %s\n", clientId.c_str());

  bool ok;
  if (MQTT_USER && MQTT_PASS) {
    Serial.println("[MQTT] Using authentication");
    ok = mqtt.connect(clientId.c_str(), MQTT_USER, MQTT_PASS, TOPIC_STATUS, 1, true, "offline");
  } else {
    Serial.println("[MQTT] No authentication (anonymous)");
    ok = mqtt.connect(clientId.c_str(), TOPIC_STATUS, 1, true, "offline");
  }

  if (ok) {
    Serial.println("[MQTT] ✓ Connected to broker!");
    
    // Publikuj status online
    mqttPublish(TOPIC_STATUS, "online", true);
    Serial.printf("[MQTT] Published to: %s\n", TOPIC_STATUS);

    // Wyślij hello message
    String hello = String("{\"device\":\"") + DEVICE_ID + "\",\"ip\":\"" + ipToString(WiFi.localIP()) + "\"}";
    mqttPublish(TOPIC_HELLO, hello, false);
    Serial.printf("[MQTT] Published to: %s\n", TOPIC_HELLO);
    
    // Subskrybuj komendy z Decision Engine
    mqtt.setCallback(onMqttMessage);
    mqtt.subscribe(TOPIC_CMD);
    Serial.printf("[MQTT] Subscribed to: %s\n", TOPIC_CMD);
    
    Serial.println("[MQTT] Ready to publish data");
  } else {
    Serial.printf("[MQTT] ✗ Connection FAILED, rc=%d\n", mqtt.state());
    Serial.println("[MQTT] Error codes: -4=timeout, -3=lost, -2=failed, -1=disconnected");
    Serial.println("[MQTT] Check broker availability and credentials");
  }
}

// ===========================
// INIT CZUJNIKÓW
// ===========================
static bool tryInitBMEOnBus(TwoWire &bus, const char* busName, int sda, int scl, uint32_t i2cClock = 100000) {
  Serial.printf("[BME] Trying bus=%s on SDA=%d, SCL=%d\n", busName, sda, scl);
  bus.end();
  delay(10);
  // Wire.begin() sam konfiguruje piny prawidłowo dla I2C (open-drain)
  // Nie używamy INPUT_PULLUP bo to blokuje I2C
  bus.begin(sda, scl);
  bus.setClock(i2cClock);

  bool any = false;
  Serial.println("[BME] Scanning I2C devices...");
  for (byte addr = 1; addr < 127; addr++) {
    bus.beginTransmission(addr);
    byte error = bus.endTransmission();
    if (error == 0) {
      any = true;
      Serial.printf("  Found I2C device at 0x%02X\n", addr);
    }
  }
  if (!any) Serial.println("  No I2C devices detected on this pin pair");

  Serial.println("[BME] Attempting to initialize BME280 at 0x76...");
  if (bme.begin(0x76, &bus)) {
    Serial.println("[BME] ✓ BME280 found at 0x76!");
    bus.setClock(400000); // przyspiesz po sukcesie
    return true;
  }
  Serial.println("[BME] Attempting to initialize BME280 at 0x77...");
  if (bme.begin(0x77, &bus)) {
    Serial.println("[BME] ✓ BME280 found at 0x77!");
    bus.setClock(400000);
    return true;
  }
  Serial.println("[BME] ✗ BME280 not found at 0x76/0x77 on this bus/pin pair");
  return false;
}

bool initBME() {
  Serial.printf("[BME] Initializing BME280 with default pins (SDA=%d, SCL=%d)\n", PIN_BME_SDA, PIN_BME_SCL);
  // Bus 0 (Wire)
  if (tryInitBMEOnBus(Wire, "Wire", PIN_BME_SDA, PIN_BME_SCL)) return true;
  Serial.println("[BME] Retrying (swapped pins) on Wire...");
  if (tryInitBMEOnBus(Wire, "Wire", PIN_BME_SCL, PIN_BME_SDA)) return true;

  // Bus 1 (I2C_ALT)
  Serial.println("[BME] Retrying on alternate I2C bus (Wire1)...");
  if (tryInitBMEOnBus(I2C_ALT, "Wire1", PIN_BME_SDA, PIN_BME_SCL)) return true;
  Serial.println("[BME] Retrying (swapped pins) on Wire1...");
  if (tryInitBMEOnBus(I2C_ALT, "Wire1", PIN_BME_SCL, PIN_BME_SDA)) return true;

  Serial.println("[BME] ✗ BME280 init failed on all bus/pin configurations");
  return false;
}

void initIO() {
  pinMode(PIN_PIR, INPUT);

  // krańcówki: INPUT_PULLUP => wciśnięta (zwarte do GND) = LOW
  pinMode(PIN_LIMIT1, INPUT_PULLUP);
  pinMode(PIN_LIMIT2, INPUT_PULLUP);
  
  // Wyjścia LED (OUTPUT)
  pinMode(PIN_LED_HEATING, OUTPUT);
  pinMode(PIN_LED_VENTILATION, OUTPUT);
  pinMode(PIN_LED_LIGHT, OUTPUT);
  
  // Inicjalnie wyłącz wszystkie LED
  digitalWrite(PIN_LED_HEATING, LOW);
  digitalWrite(PIN_LED_VENTILATION, LOW);
  digitalWrite(PIN_LED_LIGHT, LOW);
}

void initI2S() {
  i2s_config_t i2s_config = {};
  i2s_config.mode = (i2s_mode_t)(I2S_MODE_MASTER | I2S_MODE_RX);
  i2s_config.sample_rate = 16000;
  i2s_config.bits_per_sample = I2S_BITS_PER_SAMPLE_32BIT;
  i2s_config.channel_format = I2S_CHANNEL_FMT_ONLY_LEFT;
  i2s_config.communication_format = I2S_COMM_FORMAT_I2S_MSB;
  i2s_config.intr_alloc_flags = ESP_INTR_FLAG_LEVEL1;
  i2s_config.dma_buf_count = 4;
  i2s_config.dma_buf_len = 64;
  i2s_config.use_apll = false;
  i2s_config.tx_desc_auto_clear = false;
  i2s_config.fixed_mclk = 0;

  i2s_pin_config_t pin_config = {};
  pin_config.bck_io_num = PIN_I2S_BCLK;
  pin_config.ws_io_num = PIN_I2S_LRCLK;
  pin_config.data_out_num = I2S_PIN_NO_CHANGE;
  pin_config.data_in_num = PIN_I2S_DOUT;

  // usuń ewentualnie poprzedni driver (dla bezpieczeństwa)
  i2s_driver_uninstall(I2S_PORT);

  i2s_driver_install(I2S_PORT, &i2s_config, 0, NULL);
  i2s_set_pin(I2S_PORT, &pin_config);
  i2s_zero_dma_buffer(I2S_PORT);
}

// ===========================
// ODCZYTY
// ===========================
void readBME() {
  if (!data.bmeOk) return;
  data.tempC = bme.readTemperature();
  data.humRH = bme.readHumidity();
  data.presshPa = bme.readPressure() / 100.0f;
}

void readIO() {
  data.pir = digitalRead(PIN_PIR) ? 1 : 0;
  data.limit1 = (digitalRead(PIN_LIMIT1) == LOW) ? 1 : 0;
  data.limit2 = (digitalRead(PIN_LIMIT2) == LOW) ? 1 : 0;
  
  // Diagnoza - co 30 sekund
  static uint32_t lastDiag = 0;
  if (millis() - lastDiag > 30000) {
    lastDiag = millis();
    Serial.printf("[IO] Raw pin states: LIMIT1=%d (%s) | LIMIT2=%d (%s)\n",
                  digitalRead(PIN_LIMIT1),
                  digitalRead(PIN_LIMIT1) == LOW ? "LOW/PRESSED" : "HIGH/RELEASED",
                  digitalRead(PIN_LIMIT2),
                  digitalRead(PIN_LIMIT2) == LOW ? "LOW/PRESSED" : "HIGH/RELEASED");
  }
}

void readAudioLevel() {
  static int32_t dc = 0;
  static bool soundState = false;
  static int stableCounter = 0;

  data.micOk = false;

  uint32_t levelSum = 0;

  for (int i = 0; i < SAMPLE_COUNT; i++) {
    int32_t sample = 0;
    size_t bytesRead = 0;
    esp_err_t err = i2s_read(I2S_PORT, &sample, sizeof(sample), &bytesRead, portMAX_DELAY);
    if (err != ESP_OK || bytesRead != sizeof(sample)) {
      data.audioLevel = 0;
      data.soundDetected = false;
      return;
    }

    int32_t v = sample >> 14; // odrzucamy najmlodsze bity

    // prosty HPF: usuwanie składowej stałej
    dc = (dc * 999 + v) / 1000;
    v -= dc;

    levelSum += abs(v);
  }

  uint32_t level = levelSum / SAMPLE_COUNT;
  bool detected = level > SOUND_THRESHOLD;

  if (detected != soundState) {
    stableCounter++;
    if (stableCounter >= STABLE_COUNT) {
      soundState = detected;
      stableCounter = 0;
    }
  } else {
    stableCounter = 0;
  }

  data.audioLevel = level;
  data.soundDetected = soundState;
  data.micOk = true;
}

// ===========================
// JSON
// ===========================
String jsonBME() {
  return String("{\"device\":\"") + DEVICE_ID + "\",\"seq\":" + data.seq +
         ",\"temp_c\":" + String(data.tempC, 2) +
         ",\"hum_rh\":" + String(data.humRH, 2) +
         ",\"press_hpa\":" + String(data.presshPa, 2) + "}";
}

String jsonIO() {
  return String("{\"device\":\"") + DEVICE_ID + "\",\"seq\":" + data.seq +
         ",\"pir\":" + data.pir +
         ",\"limit1\":" + data.limit1 +
         ",\"limit2\":" + data.limit2 + "}";
}

String jsonAudio() {
  return String("{\"device\":\"") + DEVICE_ID + "\",\"seq\":" + data.seq +
         ",\"level\":" + String(data.audioLevel) +
         ",\"sound\":" + String(data.soundDetected ? 1 : 0) +
         ",\"ok\":" + String(data.micOk ? 1 : 0) + "}";
}

String jsonAll() {
  String s = "{";
  s += "\"device\":\"" + String(DEVICE_ID) + "\",";
  s += "\"seq\":" + String(data.seq) + ",";
  s += "\"ip\":\"" + ipToString(WiFi.localIP()) + "\",";
  s += "\"wifi_rssi\":" + String(WiFi.RSSI()) + ",";
  s += "\"bme\":{\"ok\":" + String(data.bmeOk ? 1 : 0) + ",\"temp_c\":" + String(data.tempC, 2) + ",\"hum_rh\":" + String(data.humRH, 2) + ",\"press_hpa\":" + String(data.presshPa, 2) + "},";
  s += "\"io\":{\"pir\":" + String(data.pir) + ",\"limit1\":" + String(data.limit1) + ",\"limit2\":" + String(data.limit2) + "},";
  s += "\"audio\":{\"ok\":" + String(data.micOk ? 1 : 0) + ",\"level\":" + String(data.audioLevel) + ",\"sound\":" + String(data.soundDetected ? 1 : 0) + "}";
  s += "}";
  return s;
}

// ===========================
// SERIAL STATUS (co 5s)
// ===========================
void serialStatus() {
  Serial.println("\n========== STATUS REPORT ==========");
  Serial.printf("Uptime: %lu seconds | Seq: %lu\n", millis()/1000, data.seq);
  Serial.println("-----------------------------------");
  
  // WiFi Status
  Serial.printf("WiFi: %s\n", (WiFi.status() == WL_CONNECTED) ? "✓ CONNECTED" : "✗ DISCONNECTED");
  if (WiFi.status() == WL_CONNECTED) {
    Serial.printf("  IP: %s\n", ipToString(WiFi.localIP()).c_str());
    Serial.printf("  RSSI: %d dBm\n", WiFi.RSSI());
  }
  
  // MQTT Status
  Serial.printf("MQTT: %s\n", mqtt.connected() ? "✓ CONNECTED" : "✗ DISCONNECTED");
  if (mqtt.connected()) {
    Serial.printf("  Broker: %s:%d\n", MQTT_HOST, MQTT_PORT);
  } else {
    Serial.printf("  Last error: %d\n", mqtt.state());
  }
  
  Serial.println("-----------------------------------");

  // BME280
  if (data.bmeOk) {
    Serial.printf("BME280: ✓ OK\n");
    Serial.printf("  Temperature: %.2f °C\n", data.tempC);
    Serial.printf("  Humidity: %.2f %%\n", data.humRH);
    Serial.printf("  Pressure: %.2f hPa\n", data.presshPa);
  } else {
    Serial.println("BME280: ✗ NOT FOUND");
  }

  // IO
  Serial.printf("PIR: %s | LIMIT1: %s | LIMIT2: %s\n",
                data.pir ? "DETECTED" : "clear",
                data.limit1 ? "PRESSED" : "released",
                data.limit2 ? "PRESSED" : "released");

  // Microphone
  if (data.micOk) {
    Serial.printf("Microphone: ✓ OK\n");
    Serial.printf("  Level: %lu | State: %s\n", (unsigned long)data.audioLevel, data.soundDetected ? "SOUND" : "SILENCE");
  } else {
    Serial.println("Microphone: ✗ NO DATA");
  }
  
  // Wyjścia
  Serial.printf("OUTPUTS: Heating=%d, Ventilation=%d, Light=%d\n",
                data.heating, data.ventilation, data.light);
  
  Serial.println("===================================\n");
  Serial.flush();
}

// ===========================
// MQTT CALLBACK
// ===========================
void onMqttMessage(char* topic, byte* payload, unsigned int length) {
  Serial.printf("[MQTT] Received message on topic: %s\n", topic);
  
  // Sprawdź czy to komenda dla naszego pokoju
  if (strstr(topic, TOPIC_CMD) == NULL) {
    Serial.println("[MQTT] Topic mismatch, ignoring");
    return;
  }
  
  // Parsuj JSON
  // Allokuj buffer dla JSON
  char jsonBuffer[256];
  if (length >= sizeof(jsonBuffer)) {
    Serial.println("[MQTT] Command too long, ignoring");
    return;
  }
  
  memcpy(jsonBuffer, payload, length);
  jsonBuffer[length] = '\0';
  
  Serial.printf("[MQTT] Payload: %s\n", jsonBuffer);
  
  // Parsuj JSON (proste parsowanie bez biblioteki)
  // Format: {"heating": 0/1, "ventilation": 0/1, "light": 0/1, "sequence": ...}
  
  // Szukaj wartości
  int heating = -1, ventilation = -1, light = -1;
  
  // Szukaj "heating" - skip spacje i dwukropek
  char* ptr = strstr(jsonBuffer, "\"heating\"");
  if (ptr) {
    ptr = strchr(ptr, ':');  // Znajdź dwukropek
    if (ptr) {
      heating = atoi(ptr + 1);  // Parsuj liczbę po dwukropku
    }
  }
  
  // Szukaj "ventilation"
  ptr = strstr(jsonBuffer, "\"ventilation\"");
  if (ptr) {
    ptr = strchr(ptr, ':');
    if (ptr) {
      ventilation = atoi(ptr + 1);
    }
  }
  
  // Szukaj "light"
  ptr = strstr(jsonBuffer, "\"light\"");
  if (ptr) {
    ptr = strchr(ptr, ':');
    if (ptr) {
      light = atoi(ptr + 1);
    }
  }
  
  if (heating >= 0 && ventilation >= 0 && light >= 0) {
    Serial.printf("[CMD] Applying: heating=%d, ventilation=%d, light=%d\n",
                  heating, ventilation, light);
    
    // Zaktualizuj wyjścia
    data.heating = heating;
    data.ventilation = ventilation;
    data.light = light;
    
    // Ustaw GPIO
    Serial.printf("[CMD] Setting GPIO: D7=%d, D8=%d, D11=%d\n",
                  heating ? HIGH : LOW, ventilation ? HIGH : LOW, light ? HIGH : LOW);
    digitalWrite(PIN_LED_HEATING, heating ? HIGH : LOW);
    digitalWrite(PIN_LED_VENTILATION, ventilation ? HIGH : LOW);
    digitalWrite(PIN_LED_LIGHT, light ? HIGH : LOW);
    
    Serial.println("[CMD] ✓ Outputs updated");
  } else {
    Serial.printf("[CMD] ✗ Invalid command format (h=%d, v=%d, l=%d)\n",
                  heating, ventilation, light);
  }
}

// ===========================
// SETUP / LOOP
// ===========================
void setup() {
  Serial.begin(115200);

  // ESP32-S3 USB CDC czasem potrzebuje chwili
  delay(1500);
  unsigned long t0 = millis();
  while (!Serial && millis() - t0 < 3000) { delay(10); }

  Serial.println("\n\n====================================");
  Serial.println("    ESP32-S3 MQTT SENSOR NODE");
  Serial.println("====================================");
  Serial.printf("Device ID: %s\n", DEVICE_ID);
  Serial.printf("Firmware: v1.0 (Build: %s %s)\n", __DATE__, __TIME__);
  Serial.println("====================================");

  logLine("[INIT] Initializing peripherals...");
  logLine("[INIT] IO...");
  initIO();
  logLine("[INIT] I2S...");
  initI2S();
  logLine("[INIT] BME280 (deferred)...");
  data.bmeOk = false;
  Serial.println("[INIT] BME280: init will be attempted from loop()");

  Serial.println();
  logLine("[NET] Setting up network...");
  
  // Konfiguruj MQTT przed połączeniem
  Serial.println("[MQTT] Configuring MQTT client...");
  mqtt.setServer(MQTT_HOST, MQTT_PORT);
  mqtt.setBufferSize(1024);
  mqtt.setKeepAlive(MQTT_KEEPALIVE_SEC);
  Serial.printf("[MQTT] Server: %s:%d\n", MQTT_HOST, MQTT_PORT);
  Serial.printf("[MQTT] Buffer: 1024 bytes\n");
  Serial.printf("[MQTT] Keep-alive: %d seconds\n", MQTT_KEEPALIVE_SEC);
  
  Serial.println();
  connectWiFi();
  
  if (WiFi.status() == WL_CONNECTED) {
    Serial.println();
    connectMQTT();
  } else {
    logLine("[NET] WiFi failed - MQTT connection skipped");
  }

  Serial.println();
  logLine("[INIT] Reading initial sensor values...");
  readIO();
  // readBME(); // will run after BME init succeeds in loop
  readAudioLevel();

  uint32_t now = millis();
  tBme = tIo = tAudio = tAll = tSerial = now;
  // ensure first BME init attempt runs immediately from loop
  tBmeInit = now - BME_INIT_RETRY_MS;

  Serial.println();
  serialStatus();
  Serial.println("[BOOT] Setup complete! Entering main loop...");
  Serial.println("====================================\n");
}

void loop() {
  // 1. Sprawdź i napraw połączenie WiFi
  if (WiFi.status() != WL_CONNECTED) {
    Serial.println("\n[LOOP] WiFi disconnected! Reconnecting...");
    connectWiFi();
    delay(100);
  }
  
  // 2. Sprawdź i napraw połączenie MQTT (tylko jeśli WiFi OK)
  if (WiFi.status() == WL_CONNECTED && !mqtt.connected()) {
    Serial.println("\n[LOOP] MQTT disconnected! Reconnecting...");
    connectMQTT();
    delay(100);
  }
  
  // 3. Obsłuż MQTT (keep-alive, callbacks itp.)
  if (mqtt.connected()) {
    mqtt.loop();
  }

  uint32_t now = millis();

  // 3a. Spróbuj zainicjalizować BME280 w pętli (co BME_INIT_RETRY_MS)
  if (!data.bmeOk && (now - tBmeInit) >= BME_INIT_RETRY_MS) {
    tBmeInit = now;
    Serial.println("[BME] Attempting initialization...");
    bool ok = initBME();
    data.bmeOk = ok;
    if (ok) {
      Serial.println("[BME] ✓ BME280 initialized successfully");
      // wykonaj pierwszy odczyt po udanej inicjalizacji
      readBME();
    } else {
      Serial.println("[BME] ✗ BME280 not found, will retry");
    }
  }

  // 4. Publikuj dane IO
  if (now - tIo >= PUB_IO_MS) {
    tIo = now;
    readIO();
    data.seq++;
    if (mqtt.connected()) {
      String payload = jsonIO();
      if (mqttPublish(TOPIC_IO, payload, false)) {
        // OK - publikacja udana (opcjonalnie: można logować co jakiś czas)
      }
    }
  }

  // 5. Publikuj dane BME280
  if (now - tBme >= PUB_BME_MS) {
    tBme = now;
    readBME();
    data.seq++;
    if (mqtt.connected()) {
      String payload = jsonBME();
      if (mqttPublish(TOPIC_BME, payload, false)) {
        // OK
      }
    }
  }

  // 6. Publikuj dane audio
  if (now - tAudio >= PUB_AUDIO_MS) {
    tAudio = now;
    readAudioLevel();
    data.seq++;
    if (mqtt.connected()) {
      String payload = jsonAudio();
      if (mqttPublish(TOPIC_AUDIO, payload, false)) {
        // OK
      }
    }
  }

  // 7. Publikuj wszystkie dane (JSON)
  if (now - tAll >= PUB_ALL_MS) {
    tAll = now;
    data.seq++;
    if (mqtt.connected()) {
      String payload = jsonAll();
      if (mqttPublish(TOPIC_ALL, payload, false)) {
        Serial.printf("[MQTT] Published ALL data (seq=%lu)\n", data.seq);
      }
    } else {
      Serial.println("[MQTT] Cannot publish - not connected");
    }
  }

  // 8. Wyświetl status na Serial
  if (now - tSerial >= SERIAL_STATUS_MS) {
    tSerial = now;
    serialStatus();
  }
}
