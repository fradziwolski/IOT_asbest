#!/bin/bash

# Dashboard MQTT - skrypt uruchomieniowy
# Aktywuj venv i uruchom aplikację Flask

set -e

SCRIPT_DIR="$( cd "$( dirname "${BASH_SOURCE[0]}" )" && pwd )"
cd "$SCRIPT_DIR"

# Sprawdzenie wirtualnego środowiska
if [ ! -d "venv" ]; then
    echo "✗ Błąd: Brak wirtualnego środowiska (venv)"
    echo "Utwórz je: python3 -m venv venv"
    exit 1
fi

# Aktywuj venv
source venv/bin/activate

# Sprawdzenie .env
if [ ! -f ".env" ]; then
    echo "✗ Błąd: Brak pliku .env"
    echo "Skopiuj .env.example lub utwórz nowy plik .env"
    exit 1
fi

# Zainstaluj zależności jeśli ich brakuje
python -c "import flask, paho, dotenv" 2>/dev/null || {
    echo "📦 Instalowanie zależności..."
    pip install -q -r requirements.txt
}

echo ""
echo "🚀 Uruchamianie Dashboard MQTT"
echo "📊 Dostęp: http://localhost:5000"
echo "🔌 Status: Czekam na MQTT broker..."
echo ""
echo "Aby wyjść: Ctrl+C"
echo ""

# Uruchom aplikację
python mqtt_dashboard.py
