#!/usr/bin/env python3
"""
Presence Decision Logic - Centralna logika decyzji o obecności
Używana zarówno przez decision_engine.py (do wysyłania komend do ESP32)
jak i mqtt_dashboard.py (do wyświetlania diagnostyki)

Logika:
- Uśrednianie kilkunastu ostatnich pomiarów PIR i dźwięku
- Wagi: PIR 80%, dźwięk 20%
- Próg decyzji: combined_score > 0.4
- Histereza czasowa: utrzymanie decyzji przez decay_time sekund
"""

import time
from collections import deque
from typing import Dict, Tuple


class PresenceDecider:
    """
    Decydent obecności na bazie uśredniania historii czujników
    Parametry można modyfikować w __init__
    """
    
    def __init__(
        self,
        window_size: int = 15,  # liczba pomiarów do uśredniania
        decay_time: int = 40,   # czas histerezy (sekundy)
        pir_weight: float = 0.80,  # waga PIR
        sound_weight: float = 0.20,  # waga dźwięku
        decision_threshold: float = 0.4  # próg dla decyzji
    ):
        """
        Args:
            window_size: Liczba ostatnich pomiarów do uśredniania
            decay_time: Czas (sekundy) przez który pewność spada do 0 po braku sygnału
            pir_weight: Waga PIR sensora (0-1)
            sound_weight: Waga dźwięku (0-1)
            decision_threshold: Próg (0-1) dla decyzji zajęte/puste
        """
        # Parametry logiki
        self.window_size = window_size
        self.decay_time = decay_time
        self.pir_weight = pir_weight
        self.sound_weight = sound_weight
        self.decision_threshold = decision_threshold
        
        # Historia pomiarów
        self.pir_history = deque(maxlen=window_size)
        self.sound_history = deque(maxlen=window_size)
        self.timestamps = deque(maxlen=window_size)
        
        # Stan
        self.last_presence_time = 0  # timestamp ostatniego sygnału
        self.confidence = 0.0  # bieżąca pewność (0-1)
        self.is_occupied = False  # bieżąca decyzja
        
    def update(self, pir: int, sound_level: float) -> bool:
        """
        Aktualizuj dane sensorów i oblicz nową decyzję
        
        Args:
            pir: wartość PIR (0 lub 1)
            sound_level: poziom dźwięku (0-1 lub dBFS)
            
        Returns:
            bool: decyzja czy pokój jest zajęty
        """
        # Zapisz pomiary do historii
        self.pir_history.append(pir)
        self.timestamps.append(time.time())
        
        # Normalizuj dźwięk do 0-1
        sound_normalized = self._normalize_sound(sound_level)
        self.sound_history.append(sound_normalized)
        
        # Aktualizuj timestamp jeśli mamy sygnał
        if pir == 1 or sound_normalized > 0.3:
            self.last_presence_time = time.time()
        
        # Oblicz pewność i decyzję
        self._calculate_confidence()
        self.is_occupied = self.confidence >= self.decision_threshold
        
        return self.is_occupied
    
    def _normalize_sound(self, sound_level: float) -> float:
        """
        Normalizuj poziom dźwięku do zakresu 0-1
        
        Obsługuje:
        - Wartości 0-1 (pozostaw bez zmian)
        - dBFS (-120 do 0)
        - 0-100 (procent)
        """
        sound = float(sound_level)
        
        # Jeśli już znormalizowany
        if 0 <= sound <= 1:
            return sound
        
        # dBFS (-120 do 0)
        if sound < 0:
            return max(0, min(1, (sound + 60) / 60))
        
        # 0-100 (procent)
        if sound > 1:
            return max(0, min(1, sound / 100.0))
        
        return 0
    
    def _calculate_confidence(self):
        """
        Oblicz pewność obecności na bazie historii
        """
        if not self.pir_history:
            self.confidence = 0.0
            return
        
        # Średnia z historii
        pir_avg = sum(self.pir_history) / len(self.pir_history)
        sound_avg = sum(self.sound_history) / len(self.sound_history) if self.sound_history else 0.0
        
        # Połączenie z wagami
        combined = pir_avg * self.pir_weight + sound_avg * self.sound_weight
        
        # Histereza - utrzymaj pewność jeśli było niedawno
        time_since_presence = time.time() - self.last_presence_time
        if time_since_presence < self.decay_time:
            # Liniowe opadanie
            decay_factor = 1.0 - (time_since_presence / self.decay_time)
            self.confidence = max(combined, decay_factor * 0.6)
        else:
            self.confidence = combined
    
    def get_diagnostics(self) -> Dict:
        """
        Zwróć szczegółową diagnostykę decyzji
        Używane przez dashboard do wyświetlania w debug panelu
        
        Pokazuje rzeczywistą confidence (z histerezą) oraz final_decision
        """
        if not self.pir_history:
            return {
                "pir_confidence": 0.0,
                "sound_confidence": 0.0,
                "combined_score": 0.0,
                "actual_confidence": 0.0,
                "final_decision": False,
                "reasoning": ["Brak danych sensorów"],
                "history_size": 0
            }
        
        pir_avg = sum(self.pir_history) / len(self.pir_history)
        sound_avg = sum(self.sound_history) / len(self.sound_history)
        combined = pir_avg * self.pir_weight + sound_avg * self.sound_weight
        
        reasoning = [
            f"Historia: {len(self.pir_history)} pomiarów (window_size={self.window_size})",
            f"PIR średnia: {pir_avg:.2f} (waga: {self.pir_weight*100:.0f}%)",
            f"Dźwięk średnia: {sound_avg:.2f} (waga: {self.sound_weight*100:.0f}%)",
            f"Wynik kombinowany: {combined:.3f}",
            f"Próg decyzji: {self.decision_threshold}",
            f"Rzeczywista pewność (z histerezą): {self.confidence:.3f}",
            f"Histereza: {self.decay_time}s"
        ]
        
        return {
            "pir_confidence": pir_avg,
            "sound_confidence": sound_avg,
            "combined_score": combined,
            "actual_confidence": self.confidence,  # TU jest rzeczywista confidence z histereą
            "final_decision": self.is_occupied,
            "reasoning": reasoning,
            "history_size": len(self.pir_history),
            "confidence": self.confidence
        }
    
    def get_decision(self) -> Dict:
        """
        Zwróć bieżącą decyzję (używane przez decision_engine do wysyłania do ESP32)
        """
        return {
            "is_occupied": self.is_occupied,
            "confidence": self.confidence,
            "threshold_used": self.decision_threshold
        }


# Fabryka - utwórz pojedyncze instancje dla każdego pokoju
# Mogą być importowane bezpośrednio z tego modułu
presence_deciders = {
    "room1": PresenceDecider(),
    "room2": PresenceDecider()
}


def get_or_create_decider(room_id: str) -> PresenceDecider:
    """
    Pobierz lub utwórz decider dla pokoju
    """
    if room_id not in presence_deciders:
        presence_deciders[room_id] = PresenceDecider()
    return presence_deciders[room_id]


def update_presence(room_id: str, pir: int, sound_level: float) -> bool:
    """
    Helper function - zaktualizuj pomiary i zwróć decyzję
    """
    decider = get_or_create_decider(room_id)
    return decider.update(pir, sound_level)


def get_diagnostics(room_id: str) -> Dict:
    """
    Helper function - pobierz diagnostykę dla pokoju
    """
    decider = get_or_create_decider(room_id)
    return decider.get_diagnostics()
