"""Vehicle data sources: a realistic demo simulator and a real ELM327 (python-obd) reader.

Both expose the same interface:  read() -> dict, read_dtcs() -> list[str], vin() -> str | None
"""
from __future__ import annotations

from datetime import datetime, timedelta

import numpy as np

PARAM_KEYS = ["rpm", "speed", "coolant", "load", "throttle", "voltage", "intake", "fuel"]
NAN = float("nan")


class SimSource:
    """Drive-cycle simulator with injectable fault scenarios (for demos / testing without a car)."""

    name = "Demo simulator"
    is_real = False
    SCENARIOS = ["Healthy", "Overheating", "Weak battery / alternator", "Misfire at idle", "Throttle sensor fault"]
    SCENARIO_DTCS = {
        "Healthy": [],
        "Overheating": ["P0217", "P0480"],
        "Weak battery / alternator": ["P0562", "P0620"],
        "Misfire at idle": ["P0300", "P0301"],
        "Throttle sensor fault": ["P0121", "P0101"],
    }
    RATIOS = [0, 95, 55, 38, 29, 23, 19]

    def __init__(self, scenario: str = "Healthy", seed: int | None = None):
        self.rng = np.random.default_rng(seed)
        self.scenario = scenario
        self.t = datetime.now()
        self.i = 0
        self.speed = 0.0
        self.target = 0.0
        self.hold = 0
        self.coolant = 48.0
        self.fuel = 62.0

    def read(self) -> dict:
        r = self.rng
        self.i += 1
        self.t += timedelta(seconds=1)
        sc = self.scenario
        if self.hold <= 0:
            self.target = float(r.choice([0, 0, 25, 40, 60, 80, 100, 50, 30]))
            self.hold = int(r.integers(8, 25))
        self.hold -= 1
        self.speed = max(0.0, self.speed + float(np.clip(self.target - self.speed, -6, 5)) + r.normal(0, 0.4))
        gear = min(6, 1 + int(self.speed / 20))
        rpm = max(800.0, self.speed * self.RATIOS[gear]) if self.speed > 1 else 800.0
        rpm += r.normal(0, 22)
        true_thr = float(np.clip(6 + max(0.0, self.target - self.speed) * 2.4 + self.speed * 0.12 + r.normal(0, 1.2), 0, 100))
        load = float(np.clip(14 + true_thr * 0.6 + rpm / 220 + r.normal(0, 2), 5, 100))
        # coolant
        goal = 113.0 if (sc == "Overheating" and self.i > 15) else 90.0
        rate = 0.03 if sc == "Overheating" else 0.012
        self.coolant += (goal - self.coolant) * rate + r.normal(0, 0.06)
        intake = 28 + (self.coolant - 40) * 0.15 + r.normal(0, 0.3)
        # electrical
        if rpm > 600:
            voltage = 14.1 + r.normal(0, 0.06)
            if sc == "Weak battery / alternator":
                voltage = 12.3 + 0.35 * np.sin(self.i / 6) + r.normal(0, 0.12)
                if r.random() < 0.06:
                    voltage -= 0.8
        else:
            voltage = 12.5 + r.normal(0, 0.05)
        thr = true_thr
        if sc == "Misfire at idle" and self.speed < 2:
            rpm += r.normal(0, 190) - (320 if r.random() < 0.15 else 0)
            load += r.normal(0, 6)
        if sc == "Throttle sensor fault":
            thr = 2.0 + r.normal(0, 0.05)
        self.fuel = max(3.0, self.fuel - 0.004)
        return dict(t=self.t, rpm=float(rpm), speed=float(self.speed), coolant=float(self.coolant),
                    load=float(np.clip(load, 0, 100)), throttle=float(np.clip(thr, 0, 100)),
                    voltage=float(voltage), intake=float(intake), fuel=float(self.fuel))

    def read_dtcs(self) -> list[str]:
        return list(self.SCENARIO_DTCS.get(self.scenario, []))

    def vin(self):
        return None

    def close(self) -> None:
        pass


class ELM327Source:
    """Real vehicle via an ELM327 adapter (Bluetooth serial / USB) using python-obd."""

    name = "ELM327 (OBD-II)"
    is_real = True

    def __init__(self, port: str = "", baud: str = ""):
        self.port = port.strip()
        self.baud = baud.strip()
        self.conn = None

    def connect(self) -> tuple[bool, str]:
        try:
            import obd
        except ImportError:
            return False, "python-obd is not installed (pip install obd)"
        kw = {}
        if self.port:
            kw["portstr"] = self.port
        if self.baud and self.baud != "auto":
            kw["baudrate"] = int(self.baud)
        try:
            self.conn = obd.OBD(**kw)
        except Exception as e:  # serial errors
            return False, f"Could not open adapter: {e}"
        if not self.conn.is_connected():
            status = self.conn.status()
            self.conn = None
            return False, f"No ECU response ({status}). Turn the ignition ON and check the adapter pairing/COM port."
        return True, f"Connected on {self.conn.port_name()}"

    def _q(self, cmd, unit: str | None = None) -> float:
        if cmd is None or self.conn is None:
            return NAN
        try:
            res = self.conn.query(cmd)
            if res.is_null():
                return NAN
            v = res.value
            if unit:
                v = v.to(unit)
            return float(v.magnitude)
        except Exception:
            return NAN

    def read(self) -> dict:
        import obd
        c = obd.commands
        volt = self._q(c.CONTROL_MODULE_VOLTAGE)
        if volt != volt:
            volt = self._q(getattr(c, "ELM_VOLTAGE", None))
        return dict(t=datetime.now(), rpm=self._q(c.RPM), speed=self._q(c.SPEED, "kph"),
                    coolant=self._q(c.COOLANT_TEMP), load=self._q(c.ENGINE_LOAD),
                    throttle=self._q(c.THROTTLE_POS), voltage=volt,
                    intake=self._q(c.INTAKE_TEMP), fuel=self._q(c.FUEL_LEVEL))

    def read_dtcs(self) -> list[str]:
        import obd
        try:
            res = self.conn.query(obd.commands.GET_DTC)
            if res.is_null():
                return []
            return [str(code) for code, _ in res.value]
        except Exception:
            return []

    def vin(self):
        import obd
        cmd = getattr(obd.commands, "VIN", None)
        if cmd is None or self.conn is None:
            return None
        try:
            res = self.conn.query(cmd)
            if res.is_null():
                return None
            v = res.value
            return v.decode(errors="ignore") if isinstance(v, (bytes, bytearray)) else str(v)
        except Exception:
            return None

    def close(self) -> None:
        try:
            if self.conn is not None:
                self.conn.close()
        except Exception:
            pass
        self.conn = None


def list_serial_ports() -> list[str]:
    try:
        from serial.tools import list_ports
        return [f"{p.device} — {p.description}" for p in list_ports.comports()]
    except Exception:
        return []
