"""
ontology_handler.py
Bridge between the Mesa agents and the OWL ontology (food_donation.owl).
Agents never hard-code food rules: they write facts into the ontology,
run the Pellet reasoner (which fires the 12 SWRL rules) and read back
the inferred knowledge.
"""
import os
import owlready2
from owlready2 import World, sync_reasoner_pellet

JAVA_PATH = r"C:\Users\Tech Mehal\Desktop\Protege-5.6.9-win\Protege-5.6.9\jre\bin\java.exe"
if os.path.exists(JAVA_PATH):
    owlready2.JAVA_EXE = JAVA_PATH

ONTO_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "food_donation.owl")


class OntologyHandler:
    def __init__(self, path=ONTO_FILE):
        self.world = World()                       
        self.onto = self.world.get_ontology(path).load()
        self.counter = 0
        self.reasoner_calls = 0

    def get_donors(self):
        return list(self.onto.Donor.instances())

    def get_receivers(self):
        return list(self.onto.Receiver.instances())

    def get_vehicles(self):
        return list(self.onto.DeliveryVehicle.instances())

    def add_donation(self, donor_name, food_class, kg, servings, hours, tags):
        """Create a Food + Donation individual for a new surplus offer."""
        self.counter += 1
        n = self.counter
        o = self.onto
        with o:
            food = o[food_class](f"SimFood_{n:03d}")
            food.quantityKg = float(kg)
            food.servings = int(servings)
            food.hoursUntilExpiry = int(hours)
            food.hasDietaryTag = [o[t] for t in tags]
            don = o.Donation(f"SimDonation_{n:03d}")
            don.containsFood = food
            don.donatedBy = o[donor_name]
        return don.name

    def add_vehicle(self, name, vehicle_class, capacity, fridge):
        """Fleet expansion: a new vehicle becomes a new ontology individual."""
        with self.onto:
            v = self.onto[vehicle_class](name)
            v.capacityKg = float(capacity)
            v.isRefrigerated = fridge
        return v

    def record_assignment(self, donation_name, receiver_name):
        with self.onto:
            self.onto[donation_name].assignedTo = self.onto[receiver_name]

    def record_delivery(self, donation_name, vehicle_name):
        with self.onto:
            self.onto[donation_name].deliveredBy = self.onto[vehicle_name]

    def reason(self):
        """Run Pellet: SWRL rules + OWL axioms -> inferred facts."""
        with self.onto:
            sync_reasoner_pellet(self.world, infer_property_values=True,
                                 infer_data_property_values=True, debug=0)
        self.reasoner_calls += 1

    def inspect(self, donation_name):
        """Everything the reasoner concluded about one donation."""
        o = self.onto
        d = o[donation_name]
        food = d.containsFood
        if isinstance(d, o.RejectedDonation):
            status = "Rejected"
        elif isinstance(d, o.UrgentDonation):
            status = "Urgent"
        elif isinstance(d, o.EligibleDonation):
            status = "Eligible"
        else:
            status = "Unknown"
        return {
            "status": status,
            "condition": food.hasCondition.name if food.hasCondition else None,
            "category": food.hasCategory.name if food.hasCategory else None,
            "perishability": food.hasPerishability.name if food.hasPerishability else None,
            "candidates": [r.name for r in d.candidateReceiver],        # rule R7
            "not_suitable": [r.name for r in d.notSuitableFor],         # rule R8
            "needs_fridge": bool(d.needsRefrigeration),                 # rule R9
            "vehicles": [v.name for v in d.suitableVehicle],            # rules R10-R12
        }

    def receivers_needing(self, category_name):
        """Fallback when no receiver in the same area: anyone who needs this category."""
        c = self.onto[category_name]
        return [r.name for r in self.onto.Receiver.instances() if c in r.requiresCategory]

    def save(self, filename):
        out = os.path.join(os.path.dirname(os.path.abspath(__file__)), filename)
        self.onto.save(file=out, format="rdfxml")
        return out