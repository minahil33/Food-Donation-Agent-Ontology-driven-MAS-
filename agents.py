"""
agents.py
The five agent types of the Food Waste & Donation simulation.
"""
import mesa


CATEGORY = {"CookedFood": "Cat_Cooked", "BakeryItem": "Cat_Bakery", "DairyProduct": "Cat_Dairy",
            "Fruit": "Cat_Raw", "Vegetable": "Cat_Raw", "PackagedFood": "Cat_Packaged"}
PERISH = {"CookedFood": "HighlyPerishable", "DairyProduct": "HighlyPerishable",
          "BakeryItem": "Perishable", "Fruit": "Perishable", "Vegetable": "Perishable",
          "PackagedFood": "NonPerishable"}
DEPOT = (10, 10)                                           
SPEED = {"Bike": 15, "Van": 12, "RefrigeratedVan": 12}   


def manhattan(a, b):
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


class Offer:
    """One surplus-food offer travelling through the system."""
    def __init__(self, oid, donor, food_class, kg, servings, hours, tags, tick):
        self.id = oid
        self.donor = donor
        self.food_class = food_class
        self.kg = kg
        self.servings = servings
        self.hours_left = hours
        self.tags = tags
        self.created = tick
        self.category = CATEGORY[food_class]
        self.perish = PERISH[food_class]
        self.onto_name = None          
        self.status = "New"            
        self.candidates = []
        self.vehicles = []
        self.receiver = None
        self.vehicle = None
        self.reserved = 0              
        self.state = "waiting"         

    def __repr__(self):
        return f"{self.food_class}({self.kg:.0f}kg, {self.hours_left}h)"


class DonorBase(mesa.Agent):
    def __init__(self, model, individual, pos):
        super().__init__(model)
        self.name = individual.name
        self.kind = individual.is_a[0].name
        self.pos = pos
        self.offers = []

    def post_offers(self):
        """Publish today's surplus food (comes from the scenario schedule)."""
        for spec in self.model.offer_schedule.get((self.model.hour, self.name), []):
            self.model.offer_counter += 1
            o = Offer(self.model.offer_counter, self, spec["food"], spec["kg"], spec["servings"],
                      spec["hours"], spec["tags"], self.model.hour)
            self.offers.append(o)
            self.model.new_offers.append(o)
            self.model.kg_offered += o.kg
            self.model.log(f"[{type(self).__name__} {self.name}] posts surplus {o}")

    def run_contract_net(self):
        """Contract Net Protocol: announce offer -> receivers bid -> award best."""
        for o in self.offers:
            if o.state != "waiting" or o.status not in ("Eligible", "Urgent"):
                continue
            ngos = [self.model.ngo_by_name[n] for n in o.candidates]
            if not self.model.smart:                      
                o.receiver = self.random.choice(ngos)
                o.state = "assigned"
                continue
            bids = [(ngo.bid(o), ngo) for ngo in ngos]
            bids = [(b, n) for b, n in bids if b is not None]
            if not bids:
                continue                                   
            best_bid, winner = max(bids, key=lambda x: x[0])
            winner.reserve(o)
            o.receiver, o.state = winner, "assigned"
            self.model.onto.record_assignment(o.onto_name, winner.name)
            self.model.log(f"[{type(self).__name__} {self.name}] CNP for {o}: "
                           + ", ".join(f"{n.name}={b:.2f}" for b, n in bids)
                           + f" -> awarded {winner.name}")


class RestaurantAgent(DonorBase):
    """Restaurants, bakeries, hotels: regular daily surplus."""


class DonorAgent(DonorBase):
    """Event halls and households: irregular, sometimes very large surplus."""

class FoodQualityAgent(mesa.Agent):
    def __init__(self, model):
        super().__init__(model)
        self.pos = None

    def inspect(self):
        new = self.model.new_offers
        if not new:
            return
        self.model.new_offers = []
        if not self.model.smart:                           
            for o in new:
                o.status = "Eligible"
                o.candidates = list(self.model.ngo_by_name)
                o.vehicles = [v.name for v in self.model.vehicles if v.capacity >= o.kg]
            return

        onto = self.model.onto
        for o in new:                                      
            o.onto_name = onto.add_donation(o.donor.name, o.food_class, o.kg,
                                            o.servings, o.hours_left, o.tags)
        onto.reason()                                      
        for o in new:                                    
            info = onto.inspect(o.onto_name)
            o.status = info["status"]
            if o.status == "Rejected":
                o.state = "done"
                self.model.waste(o, o.kg, "blocked_expired")
                self.model.log(f"[FoodQualityAgent] {o.onto_name} {o} -> REJECTED "
                               f"(condition={info['condition']})")
                continue
            cands = [r for r in info["candidates"] if r not in info["not_suitable"]]
            source = "same area (R7)"
            if not cands:
                cands = [r for r in onto.receivers_needing(info["category"])
                         if r not in info["not_suitable"]]
                source = "other areas"
            o.candidates = cands
            o.vehicles = info["vehicles"]
            self.model.log(f"[FoodQualityAgent] {o.onto_name} {o} -> {o.status}, "
                           f"condition={info['condition']}, fridge={info['needs_fridge']}, "
                           f"candidates {source}={cands}, excluded={info['not_suitable']}, "
                           f"vehicles={o.vehicles}")

    def monitor(self):
        """Discard food that expires while still waiting for pickup."""
        if not self.model.smart:
            return
        for o in self.model.all_offers():
            if o.state in ("waiting", "assigned") and o.hours_left <= 0:
                if o.reserved:
                    o.receiver.remaining += o.reserved
                if o.vehicle:
                    o.vehicle.task = None
                o.state = "done"
                self.model.waste(o, o.kg, "expired_waiting")
                self.model.log(f"[FoodQualityAgent] {o} expired before pickup -> discarded")


class NGOAgent(mesa.Agent):
    def __init__(self, model, individual, pos):
        super().__init__(model)
        self.name = individual.name
        self.kind = individual.is_a[0].name
        self.pos = pos
        self.capacity = individual.capacityServings or 100
        self.requires = [c.name for c in individual.requiresCategory]
        self.avoids = [t.name for t in individual.avoidsDietaryTag]
        self.remaining = self.capacity
        self.fed = 0

    def new_day(self):
        self.remaining = self.capacity

    def bid(self, offer):
        """Bid = how much of the offer I can use x free capacity, discounted by distance."""
        if self.remaining <= 0:
            return None                                    
        coverage = min(self.remaining, offer.servings) / offer.servings
        dist = manhattan(self.pos, offer.donor.pos)
        return coverage * (self.remaining / self.capacity) / (1 + dist / 10)

    def reserve(self, offer):
        offer.reserved = min(self.remaining, offer.servings)
        self.remaining -= offer.reserved

    def receive(self, o):
        """What really happens at the door (same rules for both scenarios)."""
        if o.hours_left <= 0:
            self.model.unsafe(o)
            return
        if o.category not in self.requires:
            self.model.waste(o, o.kg, "wrong_category")
            return
        if set(o.tags) & set(self.avoids):
            self.model.waste(o, o.kg, "dietary_conflict")
            return
        usable = o.reserved if o.reserved else min(o.servings, max(self.remaining, 0))
        if not o.reserved:
            self.remaining -= usable
        self.fed += usable
        self.model.save_food(o, o.kg * usable / o.servings, usable)
        if usable < o.servings:
            self.model.waste(o, o.kg * (o.servings - usable) / o.servings, "over_capacity")


class DeliveryAgent(mesa.Agent):
    def __init__(self, model, individual, pos):
        super().__init__(model)
        self.name = individual.name
        self.kind = individual.is_a[0].name
        self.pos = pos
        self.capacity = individual.capacityKg
        self.fridge = bool(individual.isRefrigerated)
        self.speed = SPEED.get(self.kind, 3)
        self.task = None
        self.phase = None

    @property
    def idle(self):
        return self.task is None

    def eta(self, offer):
        """Hours needed to pick up and drop off this offer."""
        to_donor = manhattan(self.pos, offer.donor.pos)
        to_receiver = manhattan(offer.donor.pos, offer.receiver.pos)
        return -(-to_donor // self.speed) + -(-to_receiver // self.speed)   

    def assign(self, offer):
        self.task, self.phase = offer, "pickup"
        offer.vehicle = self

    def _step_towards(self, target):
        x, y = self.pos
        for _ in range(self.speed):
            if (x, y) == target:
                break
            if x != target[0]:
                x += 1 if target[0] > x else -1
            else:
                y += 1 if target[1] > y else -1
        self.pos = (x, y)
        return self.pos == target

    def move(self):
        o = self.task
        if o is None:
            self._step_towards(DEPOT)             
            return
        if o.state == "done":                     
            self.task = None
            return
        if self.phase == "pickup" and self._step_towards(o.donor.pos):
            self.phase, o.state = "dropoff", "in_transit"
        elif self.phase == "dropoff" and self._step_towards(o.receiver.pos):
            o.state = "done"
            self.model.deliveries += 1
            self.model.total_delivery_time += self.model.hour + 1 - o.created
            if self.model.smart:
                self.model.onto.record_delivery(o.onto_name, self.name)
            self.model.log(f"[DeliveryAgent {self.name}] delivered {o} to {o.receiver.name}")
            o.receiver.receive(o)
            self.task = None