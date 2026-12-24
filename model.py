"""
model.py
Mesa model: one tick = one hour in Lahore.
smart=True  -> agents use the ontology + Pellet reasoner (SWRL rules)
smart=False -> baseline: no checks, random receiver, random vehicle
"""
import random
import mesa
from collections import defaultdict
from ontology_handler import OntologyHandler
from agents import (RestaurantAgent, DonorAgent, FoodQualityAgent,
                    NGOAgent, DeliveryAgent, manhattan, DEPOT)

AREA_CENTER = {"Gulberg": (6, 14), "DHA": (16, 4), "Johar_Town": (3, 4), "Model_Town": (15, 16)}
OFFSETS = [(0, 0), (2, 1), (-1, 2), (1, -2), (-2, -1)]


def build_schedule(seed, hours):
    """Same surplus stream for both scenarios -> fair comparison."""
    rng = random.Random(seed)
    sched = defaultdict(list)

    def add(t, donor, food, kg, hrs, tags):
        if t < hours:
            sched[(t, donor)].append({"food": food, "kg": round(kg, 1), "servings": round(kg * 4),
                                      "hours": hrs, "tags": tags})

    for day in range(hours // 24 + 1):
        b = day * 24
        for h in (15, 23):                                   
            add(b + h, "Lahori_Karahi_House", "CookedFood", rng.uniform(6, 15),
                -1 if rng.random() < 0.1 else rng.randint(2, 6), ["Halal"])
        tags = ["Vegetarian"] + (["ContainsNuts"] if rng.random() < 0.4 else []) \
            + (["HighSugar"] if rng.random() < 0.5 else [])
        add(b + 21, "Gulberg_Bakers", "BakeryItem", rng.uniform(2, 6),
            -3 if rng.random() < 0.15 else rng.randint(8, 30), tags)
        add(b + 11, "Grand_Royal_Hotel", "DairyProduct", rng.uniform(5, 20),
            rng.randint(3, 12), ["Halal", "Vegetarian"])
        add(b + 16, "Grand_Royal_Hotel", "PackagedFood", rng.uniform(5, 15), 300,
            ["SugarFree"] if rng.random() < 0.5 else ["HighSugar"])
        add(b + 23, "Grand_Royal_Hotel", "CookedFood", rng.uniform(10, 25),
            rng.randint(2, 6), ["Halal"])
        if rng.random() < 0.7:                               # wedding / event tonight
            add(b + 22, "Jasmine_Marquee", "CookedFood", rng.uniform(30, 70),
                rng.randint(3, 6), ["Halal"])
        if rng.random() < 0.6:
            add(b + 10, "Ali_Household", rng.choice(["Fruit", "Vegetable"]),
                rng.uniform(5, 25), rng.randint(48, 96), ["Vegetarian"])
    return sched


class FoodDonationModel(mesa.Model):
    def __init__(self, smart=True, hours=48, seed=7, extra_ref_vans=0, verbose=False):
        super().__init__()
        self.smart, self.hours, self.verbose = smart, hours, verbose
        self.hour = 0
        self.random.seed(seed)
        self.onto = OntologyHandler()
        self.offer_schedule = build_schedule(seed, hours)
        for i in range(extra_ref_vans):                  
            self.onto.add_vehicle(f"RefVan_{i + 2:02d}", "RefrigeratedVan", 80, True)
        self.offer_counter = 0
        self.new_offers = []

        self.kg_offered = self.kg_saved = self.kg_wasted = self.kg_unsafe = 0.0
        self.servings_fed = self.unsafe_count = self.deliveries = 0
        self.total_delivery_time = 0
        self.waste_reasons = defaultdict(float)

        area_count = defaultdict(int)

        def place(ind):
            area = ind.locatedIn.name
            dx, dy = OFFSETS[area_count[area] % len(OFFSETS)]
            area_count[area] += 1
            cx, cy = AREA_CENTER[area]
            return (cx + dx, cy + dy)

        self.donors = []
        for ind in self.onto.get_donors():
            if not ind.name.startswith("Sim"):
                cls = RestaurantAgent if ind.is_a[0].name in ("Restaurant", "BakeryShop", "Hotel") \
                    else DonorAgent
                self.donors.append(cls(self, ind, place(ind)))
        self.ngo_by_name = {ind.name: NGOAgent(self, ind, place(ind))
                            for ind in self.onto.get_receivers()}
        self.vehicles = [DeliveryAgent(self, ind, DEPOT) for ind in self.onto.get_vehicles()]
        self.quality = FoodQualityAgent(self)

        self.datacollector = mesa.DataCollector(model_reporters={
            "kg_saved": "kg_saved", "kg_wasted": "kg_wasted", "kg_unsafe": "kg_unsafe",
            "servings_fed": "servings_fed"})

    def log(self, msg):
        if self.verbose:
            print(f"  h{self.hour:02d} {msg}")

    def all_offers(self):
        for d in self.donors:
            yield from d.offers

    def save_food(self, o, kg, servings):
        self.kg_saved += kg
        self.servings_fed += servings

    def waste(self, o, kg, reason):
        self.kg_wasted += kg
        self.waste_reasons[reason] += kg

    def unsafe(self, o):
        self.kg_unsafe += o.kg
        self.unsafe_count += 1
        self.log(f"  !! UNSAFE food reached {o.receiver.name}: {o}")

    def dispatch(self):
        pending = [o for o in self.all_offers() if o.state == "assigned" and o.vehicle is None]
        if self.smart:
            pending.sort(key=lambda o: o.hours_left)        
        for o in pending:
            free = [v for v in self.vehicles if v.idle and v.name in o.vehicles]
            if not free:
                continue
            if self.smart:
           
                free = [v for v in free if v.eta(o) <= o.hours_left]
                if not free:
                    continue
                v = min(free, key=lambda v: v.eta(o))
            else:
                v = self.random.choice(free)
            v.assign(o)
            self.log(f"[Dispatch] {v.name} ({v.kind}) -> {o} from {o.donor.name} to {o.receiver.name}")

    def age_food(self):
        for o in self.all_offers():
            if o.state in ("waiting", "assigned"):
                o.hours_left -= 1
            elif o.state == "in_transit":
                fast = o.perish == "HighlyPerishable" and not o.vehicle.fridge
                o.hours_left -= 2 if fast else 1

    def step(self):
        if self.hour > 0 and self.hour % 24 == 0:
            self.agents_by_type[NGOAgent].do("new_day")
        self.agents_by_type[RestaurantAgent].do("post_offers")
        if DonorAgent in self.agents_by_type:
            self.agents_by_type[DonorAgent].do("post_offers")
        self.quality.inspect()
        for d in self.donors:
            d.run_contract_net()
        self.dispatch()
        self.agents_by_type[DeliveryAgent].do("move")
        self.age_food()
        self.quality.monitor()
        self.datacollector.collect(self)
        self.hour += 1

    def run(self, drain=12):
        for _ in range(self.hours + drain):
            self.step()
        # food still in the system at the end
        for o in self.all_offers():
            if o.state != "done":
                self.waste_reasons["not_delivered_in_time"] += o.kg
                self.kg_wasted += o.kg

    def summary(self):
        avg = self.total_delivery_time / self.deliveries if self.deliveries else 0
        return {"Food offered (kg)": self.kg_offered, "Food saved (kg)": self.kg_saved,
                "Food wasted (kg)": self.kg_wasted, "Unsafe food delivered (kg)": self.kg_unsafe,
                "Unsafe deliveries": self.unsafe_count, "People fed (servings)": self.servings_fed,
                "Deliveries": self.deliveries, "Avg delivery time (h)": avg,
                "Reasoner calls": self.onto.reasoner_calls}