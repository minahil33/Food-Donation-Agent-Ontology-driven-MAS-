"""
export.py
Runs both scenarios, records every hour (agent positions, food offers,
metrics, events) and writes sim_data.js for dashboard.html.
Usage:  python export.py   ->  then open dashboard.html in the browser
"""
import json
from model import FoodDonationModel, AREA_CENTER
from agents import DEPOT

HOURS, SEED, EXTRA_VANS = 48, 7, 0


class RecordingModel(FoodDonationModel):
    """Same model, but it remembers what happened in every hour."""

    def __init__(self, **kw):
        self.tick_events, self.tick_outcomes = [], []
        super().__init__(**kw)
        self.frames = []


    def log(self, msg):
        self.tick_events.append(msg)
        super().log(msg)

    def save_food(self, o, kg, servings):
        super().save_food(o, kg, servings)
        self.tick_outcomes.append({"type": "saved", "at": o.receiver.name, "kg": round(kg, 1)})

    def waste(self, o, kg, reason):
        super().waste(o, kg, reason)
        at = o.receiver.name if o.receiver and reason != "expired_waiting" else o.donor.name
        self.tick_outcomes.append({"type": reason, "at": at, "kg": round(kg, 1)})

    def unsafe(self, o):
        super().unsafe(o)
        self.tick_outcomes.append({"type": "unsafe", "at": o.receiver.name, "kg": round(o.kg, 1)})

    def step(self):
        hour = self.hour
        self.tick_events, self.tick_outcomes = [], []
        super().step()
        self.frames.append(self.snapshot(hour))

    def snapshot(self, hour):
        offers = []
        for o in self.all_offers():
            if o.state in ("waiting", "assigned", "in_transit"):
                offers.append({"id": o.id, "donor": o.donor.name, "food": o.food_class,
                               "kg": round(o.kg, 1), "h": o.hours_left, "status": o.status,
                               "state": o.state, "recv": o.receiver.name if o.receiver else None})
        return {
            "hour": hour,
            "vehicles": [{"n": v.name, "x": v.pos[0], "y": v.pos[1],
                          "load": v.task.id if v.task else None,
                          "phase": v.phase if v.task else None} for v in self.vehicles],
            "offers": offers,
            "remaining": {n: a.remaining for n, a in self.ngo_by_name.items()},
            "m": {"saved": round(self.kg_saved, 1), "wasted": round(self.kg_wasted, 1),
                  "unsafe": round(self.kg_unsafe, 1), "fed": self.servings_fed,
                  "deliveries": self.deliveries, "offered": round(self.kg_offered, 1)},
            "reasons": {k: round(v, 1) for k, v in self.waste_reasons.items()},
            "events": self.tick_events,
            "outcomes": self.tick_outcomes,
        }


def static_info(m):
    return {
        "grid": 20, "depot": DEPOT,
        "areas": {k: v for k, v in AREA_CENTER.items()},
        "donors": [{"n": d.name, "kind": d.kind, "agent": type(d).__name__,
                    "x": d.pos[0], "y": d.pos[1]} for d in m.donors],
        "receivers": [{"n": r.name, "kind": r.kind, "x": r.pos[0], "y": r.pos[1],
                       "cap": r.capacity, "requires": r.requires, "avoids": r.avoids}
                      for r in m.ngo_by_name.values()],
        "vehicles": [{"n": v.name, "kind": v.kind, "fridge": v.fridge, "cap": v.capacity}
                     for v in m.vehicles],
    }


def record(smart):
    print("Running", "ontology agents..." if smart else "random baseline...")
    m = RecordingModel(smart=smart, hours=HOURS, seed=SEED, extra_ref_vans=EXTRA_VANS)
    m.run()
    return m


smart = record(True)
base = record(False)
data = {"static": static_info(smart), "hours": HOURS,
        "ontology": {"frames": smart.frames, "summary": smart.summary()},
        "random": {"frames": base.frames, "summary": base.summary()}}
with open("sim_data.js", "w", encoding="utf-8") as f:
    f.write("const SIM = " + json.dumps(data) + ";\n")
print("Saved sim_data.js  ->  now open dashboard.html in your browser")