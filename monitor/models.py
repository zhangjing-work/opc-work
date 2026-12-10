from dataclasses import dataclass
from typing import Any, Dict, List, Optional


@dataclass
class Reading:
    name: str
    value: Any
    unit: str
    quality: str = "good"

    def to_dict(self) -> Dict[str, object]:
        return {
            "name": self.name,
            "value": self.value,
            "unit": self.unit,
            "quality": self.quality,
        }


@dataclass
class Snapshot:
    timestamp: str
    connected: bool
    source: str
    readings: List[Reading]
    error: Optional[str] = None

    def to_dict(self, alerts: Optional[List[Dict[str, str]]] = None) -> Dict[str, object]:
        return {
            "timestamp": self.timestamp,
            "connected": self.connected,
            "source": self.source,
            "readings": [reading.to_dict() for reading in self.readings],
            "alerts": alerts or [],
            "error": self.error,
        }
