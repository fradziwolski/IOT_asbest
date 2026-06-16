#!/bin/bash

# VERIFICATION CHECKLIST - Decision Engine Implementation
# Ten script sprawdza czy wszystko zostało prawidłowo zainstalowane

echo "🔍 VERIFICATION CHECKLIST - Decision Engine"
echo "==========================================="
echo ""

PROJECT_DIR="/home/pi/projects/asbest"
ERRORS=0

# 1. Sprawdź Python files
echo "1️⃣ Sprawdzam pliki Python..."
FILES_PY=(
    "decision_engine.py"
    "test_decision_engine.py"
    "test_scenarios.py"
)

for f in "${FILES_PY[@]}"; do
    if [ -f "$PROJECT_DIR/$f" ]; then
        LINES=$(wc -l < "$PROJECT_DIR/$f")
        echo "   ✅ $f ($LINES linii)"
    else
        echo "   ❌ $f BRAK!"
        ((ERRORS++))
    fi
done
echo ""

# 2. Sprawdź pliki dokumentacji
echo "2️⃣ Sprawdzam dokumentację..."
DOCS=(
    "DECISION_ENGINE_README.md"
    "DECISION_ENGINE_GUIDE.md"
    "DECISION_ENGINE_TECHNICAL.md"
    "QUICKSTART_DECISION_ENGINE.md"
    "IMPLEMENTATION_SUMMARY.md"
    "CHANGES_SUMMARY.md"
)

for f in "${DOCS[@]}"; do
    if [ -f "$PROJECT_DIR/$f" ]; then
        LINES=$(wc -l < "$PROJECT_DIR/$f")
        echo "   ✅ $f ($LINES linii)"
    else
        echo "   ❌ $f BRAK!"
        ((ERRORS++))
    fi
done
echo ""

# 3. Sprawdź pliki konfiguracyjne
echo "3️⃣ Sprawdzam pliki konfiguracyjne..."
CONFIGS=(
    "decision-engine.service"
    "start_decision_engine.sh"
)

for f in "${CONFIGS[@]}"; do
    if [ -f "$PROJECT_DIR/$f" ]; then
        echo "   ✅ $f"
    else
        echo "   ❌ $f BRAK!"
        ((ERRORS++))
    fi
done
echo ""

# 4. Sprawdź C++ pliki
echo "4️⃣ Sprawdzam modyfikacje C++..."
ESP32_FILES=(
    "ESP32/asbest_esp32_room/src/main.cpp"
    "ESP32/asbest_esp32_room2/src/main.cpp"
)

for f in "${ESP32_FILES[@]}"; do
    if [ -f "$PROJECT_DIR/$f" ]; then
        # Sprawdź czy zawiera nowe piny
        if grep -q "PIN_LED_HEATING" "$PROJECT_DIR/$f"; then
            echo "   ✅ $f (zawiera PIN_LED_HEATING)"
        else
            echo "   ⚠️  $f (nie zawiera PIN_LED_HEATING!)"
            ((ERRORS++))
        fi
        
        # Sprawdź czy zawiera callback
        if grep -q "onMqttMessage" "$PROJECT_DIR/$f"; then
            echo "      ✅ zawiera onMqttMessage"
        else
            echo "      ❌ brak onMqttMessage!"
            ((ERRORS++))
        fi
        
        # Sprawdź czy zawiera subscribe
        if grep -q "TOPIC_CMD" "$PROJECT_DIR/$f"; then
            echo "      ✅ zawiera TOPIC_CMD"
        else
            echo "      ❌ brak TOPIC_CMD!"
            ((ERRORS++))
        fi
    else
        echo "   ❌ $f BRAK!"
        ((ERRORS++))
    fi
done
echo ""

# 5. Sprawdź dependencje Python
echo "5️⃣ Sprawdzam dependencje Python..."
cd "$PROJECT_DIR"
source venv/bin/activate 2>/dev/null

if python3 -c "import paho.mqtt" 2>/dev/null; then
    echo "   ✅ paho-mqtt"
else
    echo "   ❌ paho-mqtt BRAK"
    ((ERRORS++))
fi

if python3 -c "import dotenv" 2>/dev/null; then
    echo "   ✅ python-dotenv"
else
    echo "   ❌ python-dotenv BRAK"
    ((ERRORS++))
fi
echo ""

# 6. Sprawdź czy Decision Engine się parsuje
echo "6️⃣ Sprawdzam syntax Python..."
if python3 -m py_compile "$PROJECT_DIR/decision_engine.py" 2>/dev/null; then
    echo "   ✅ decision_engine.py - syntax OK"
else
    echo "   ❌ decision_engine.py - syntax ERROR"
    ((ERRORS++))
fi

if python3 -m py_compile "$PROJECT_DIR/test_decision_engine.py" 2>/dev/null; then
    echo "   ✅ test_decision_engine.py - syntax OK"
else
    echo "   ❌ test_decision_engine.py - syntax ERROR"
    ((ERRORS++))
fi
echo ""

# 7. Sprawdź .env
echo "7️⃣ Sprawdzam .env..."
if [ -f "$PROJECT_DIR/.env" ]; then
    echo "   ✅ .env exists"
else
    echo "   ⚠️  .env BRAK - Decision Engine będzie używać defaults"
fi
echo ""

# 8. Sprawdź requirements.txt
echo "8️⃣ Sprawdzam requirements.txt..."
if grep -q "paho-mqtt" "$PROJECT_DIR/requirements.txt"; then
    echo "   ✅ paho-mqtt w requirements.txt"
else
    echo "   ⚠️  paho-mqtt nie w requirements.txt"
fi

if grep -q "python-dotenv" "$PROJECT_DIR/requirements.txt"; then
    echo "   ✅ python-dotenv w requirements.txt"
else
    echo "   ⚠️  python-dotenv nie w requirements.txt"
fi
echo ""

# 9. Podsumowanie
echo "==========================================="
if [ $ERRORS -eq 0 ]; then
    echo "✅ WSZYSTKO OK! System jest gotowy do uruchomienia."
    echo ""
    echo "Aby uruchomić Decision Engine:"
    echo "  python3 decision_engine.py"
    echo ""
    echo "Aby uruchomić testy:"
    echo "  python3 test_decision_engine.py"
    echo ""
    echo "Aby uruchomić scenariusze:"
    echo "  python3 test_scenarios.py"
else
    echo "❌ Znaleziono $ERRORS błędów!"
    echo "   Zainstaluj brakujące pliki i spróbuj ponownie."
fi
echo ""
