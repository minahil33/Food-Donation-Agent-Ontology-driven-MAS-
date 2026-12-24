"""
run.py
Runs both scenarios on the same surplus stream and compares them.
"""
import time
import matplotlib.pyplot as plt
from model import FoodDonationModel

HOURS, SEED = 48, 7
SMART_C, RANDOM_C = "#2a78d6", "#eb6834"      

def run(smart, verbose):
    name = "ONTOLOGY-BASED AGENTS" if smart else "RANDOM BASELINE"
    print(f"\n========== {name} ==========")
    t = time.time()
    m = FoodDonationModel(smart=smart, hours=HOURS, seed=SEED, extra_ref_vans=0, verbose=verbose)
    m.run()
    print(f"(finished in {time.time() - t:.1f}s)")
    return m


smart = run(True, verbose=True)
base = run(False, verbose=False)
out = smart.onto.save("food_donation_after_sim.owl")
print(f"\nOntology with simulated donations saved -> {out}")

s1, s2 = smart.summary(), base.summary()
print(f"\n{'Metric':32}{'Ontology':>12}{'Random':>12}")
print("-" * 56)
for k in s1:
    print(f"{k:32}{s1[k]:>12.1f}{s2[k]:>12.1f}")
print("\nWaste reasons (kg):")
for r in sorted(set(smart.waste_reasons) | set(base.waste_reasons)):
    print(f"  {r:28}{smart.waste_reasons.get(r, 0):>10.1f}{base.waste_reasons.get(r, 0):>12.1f}")

d1 = smart.datacollector.model_vars          
d2 = base.datacollector.model_vars
plt.rcParams.update({"axes.spines.top": False, "axes.spines.right": False,
                     "axes.grid": True, "grid.color": "#e6e6e6", "font.size": 10})
fig, ax = plt.subplots(2, 2, figsize=(13, 8.5))
fig.suptitle("Ontology-based agents vs random baseline (48 hours, Lahore)", fontsize=14)


def lines(a, col, title, ylabel):
    for data, color, label in ((d1, SMART_C, "Ontology agents"), (d2, RANDOM_C, "Random baseline")):
        hrs = list(range(len(data[col])))
        a.plot(hrs, data[col], color=color, lw=2, label=label)
        a.text(hrs[-1], data[col][-1], f" {data[col][-1]:.0f}", color="#333", va="center")
    a.set_title(title, loc="left")
    a.set_xlabel("Hour")
    a.set_ylabel(ylabel)
    a.legend(frameon=False)


lines(ax[0, 0], "kg_saved", "Food saved (cumulative)", "kg")
lines(ax[0, 1], "servings_fed", "People fed (cumulative)", "servings")

cats = ["Saved", "Wasted", "Unsafe delivered"]
v1 = [s1["Food saved (kg)"], s1["Food wasted (kg)"], s1["Unsafe food delivered (kg)"]]
v2 = [s2["Food saved (kg)"], s2["Food wasted (kg)"], s2["Unsafe food delivered (kg)"]]
x = range(len(cats))
w = 0.38
b1 = ax[1, 0].bar([i - w / 2 - 0.01 for i in x], v1, w, color=SMART_C, label="Ontology agents")
b2 = ax[1, 0].bar([i + w / 2 + 0.01 for i in x], v2, w, color=RANDOM_C, label="Random baseline")
ax[1, 0].bar_label(b1, fmt="%.0f", padding=2)
ax[1, 0].bar_label(b2, fmt="%.0f", padding=2)
ax[1, 0].set_xticks(list(x), cats)
ax[1, 0].set_title("Where did the food go?", loc="left")
ax[1, 0].set_ylabel("kg")
ax[1, 0].grid(axis="x", visible=False)
ax[1, 0].legend(frameon=False)


reasons = sorted(set(smart.waste_reasons) | set(base.waste_reasons))
y = range(len(reasons))
h = 0.38
r1 = ax[1, 1].barh([i - h / 2 - 0.01 for i in y], [smart.waste_reasons.get(r, 0) for r in reasons],
                   h, color=SMART_C, label="Ontology agents")
r2 = ax[1, 1].barh([i + h / 2 + 0.01 for i in y], [base.waste_reasons.get(r, 0) for r in reasons],
                   h, color=RANDOM_C, label="Random baseline")
ax[1, 1].bar_label(r1, fmt="%.0f", padding=2)
ax[1, 1].bar_label(r2, fmt="%.0f", padding=2)
ax[1, 1].set_yticks(list(y), [r.replace("_", " ") for r in reasons])
ax[1, 1].set_title("Why was food wasted?", loc="left")
ax[1, 1].set_xlabel("kg")
ax[1, 1].grid(axis="y", visible=False)
ax[1, 1].legend(frameon=False)

plt.tight_layout()
plt.savefig("results.png", dpi=150)
print("\nCharts saved -> results.png")
plt.show()