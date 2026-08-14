"""
Alarm state machine, K-Chief style behaviour:

  NORMAL -> ACTIVE_UNACK  (new alarm occurs)
  ACTIVE_UNACK -> ACTIVE_ACK   (operator acknowledges while still in alarm)
  ACTIVE_ACK -> NORMAL         (condition clears - already acked, alarm removed)
  ACTIVE_UNACK -> RTN_UNACK    (condition clears BEFORE operator acked)
  RTN_UNACK -> NORMAL          (operator acknowledges after it already cleared)

An alarm is only fully removed from the active list once it is BOTH
back to normal AND acknowledged - this mirrors real alarm/monitoring
systems (K-Chief, most class-approved AMS) where a fleeting alarm still
demands operator acknowledgement.
"""
from dataclasses import dataclass, field
from typing import Optional
import database as db


@dataclass
class ActiveAlarm:
    tag: str
    description: str
    module_id: str
    alarm_type: str      # HH / H / L / LL / DIGITAL
    priority: str         # CRITICAL / WARNING / STATUS
    value: str
    state: str            # ACTIVE_UNACK / ACTIVE_ACK / RTN_UNACK
    row_id: int
    active_ts: str
    ack_ts: Optional[str] = None


class AlarmEngine:
    def __init__(self):
        self.active: dict[str, ActiveAlarm] = {}
        self.silenced = False
        self.unsilence_pending = False  # set True whenever a NEW alarm occurs

    @staticmethod
    def _analog_alarm_type(value, limits):
        hh, h, l, ll = limits.get("HH"), limits.get("H"), limits.get("L"), limits.get("LL")
        if hh is not None and value >= hh:
            return "HH", "CRITICAL"
        if h is not None and value >= h:
            return "H", "WARNING"
        if ll is not None and value <= ll:
            return "LL", "CRITICAL"
        if l is not None and value <= l:
            return "L", "WARNING"
        return None, None

    def evaluate_point(self, module_id, module_type, point, raw_value, scaled_value):
        """Returns current alarm_type/priority (or None, None) for a single point."""
        if module_type == "AI":
            return self._analog_alarm_type(scaled_value, point.get("alarm", {}))
        if module_type == "DI":
            alarm_state = point.get("alarm_state")
            if alarm_state is not None and raw_value == alarm_state:
                return "DIGITAL", point.get("priority", "WARNING")
            return None, None
        return None, None

    def update(self, module_id, module_type, point, raw_value, scaled_value):
        tag = point["tag"]
        alarm_type, priority = self.evaluate_point(module_id, module_type, point, raw_value, scaled_value)
        existing = self.active.get(tag)
        display_value = scaled_value if scaled_value is not None else raw_value

        if alarm_type:  # condition currently abnormal
            if existing is None:
                row_id = db.log_new_alarm(tag, point["desc"], alarm_type, priority, display_value)
                self.active[tag] = ActiveAlarm(
                    tag=tag, description=point["desc"], module_id=module_id,
                    alarm_type=alarm_type, priority=priority, value=str(display_value),
                    state="ACTIVE_UNACK", row_id=row_id, active_ts=db.now_iso(),
                )
                self.unsilence_pending = True
            else:
                existing.alarm_type = alarm_type
                existing.priority = priority
                existing.value = str(display_value)
                if existing.state == "RTN_UNACK":
                    existing.state = "ACTIVE_UNACK"  # re-alarmed before being acked
        else:  # condition currently normal
            if existing is not None:
                if existing.state == "ACTIVE_ACK":
                    db.clear_alarm(existing.row_id)
                    del self.active[tag]
                elif existing.state == "ACTIVE_UNACK":
                    existing.state = "RTN_UNACK"
                # RTN_UNACK stays until acked

    def ack(self, tag, ack_by="OPERATOR"):
        a = self.active.get(tag)
        if not a:
            return
        db.ack_alarm(a.row_id, ack_by)
        if a.state == "RTN_UNACK":
            db.clear_alarm(a.row_id)
            del self.active[tag]
        else:
            a.state = "ACTIVE_ACK"
            a.ack_ts = db.now_iso()

    def ack_all(self, ack_by="OPERATOR"):
        for tag in list(self.active.keys()):
            self.ack(tag, ack_by)

    def has_unacked(self):
        return any(a.state in ("ACTIVE_UNACK", "RTN_UNACK") for a in self.active.values())

    def to_list(self):
        order = {"CRITICAL": 0, "WARNING": 1, "STATUS": 2}
        items = sorted(
            self.active.values(),
            key=lambda a: (order.get(a.priority, 9), a.state != "ACTIVE_UNACK", a.active_ts),
        )
        return [
            {
                "tag": a.tag, "description": a.description, "module_id": a.module_id,
                "alarm_type": a.alarm_type, "priority": a.priority, "value": a.value,
                "state": a.state, "active_ts": a.active_ts, "ack_ts": a.ack_ts,
            }
            for a in items
        ]
