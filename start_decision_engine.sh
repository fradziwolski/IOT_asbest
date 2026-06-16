#!/bin/bash

# Decision Engine Start Script
# Uruchamia Decision Engine z logowaniem

set -e

PROJECT_DIR="/home/pi/projects/asbest"
LOG_DIR="/var/log/asbest"
LOG_FILE="$LOG_DIR/decision_engine.log"

# Twórz katalog logów
mkdir -p "$LOG_DIR"
chmod 755 "$LOG_DIR"

echo "🚀 Uruchamianie Decision Engine..."
echo "📁 Projekt: $PROJECT_DIR"
echo "📝 Logi: $LOG_FILE"
echo ""

# Włącz venv
cd "$PROJECT_DIR"
source venv/bin/activate

# Uruchom Decision Engine z logowaniem
python3 decision_engine.py 2>&1 | tee -a "$LOG_FILE"
