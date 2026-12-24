import owlready2
owlready2.JAVA_EXE = r"C:\Users\Tech Mehal\Desktop\Protege-5.6.9-win\Protege-5.6.9\jre\bin\java.exe"

from owlready2 import *
onto = get_ontology("food_donation.owl").load()
print("Classes:", len(list(onto.classes())))
print("Rules:", len(list(onto.rules())))

with onto:
    sync_reasoner_pellet(infer_property_values=True, infer_data_property_values=True)

print("Rejected:", list(onto.RejectedDonation.instances()))
print("Urgent:", list(onto.UrgentDonation.instances()))
print("Donation_001 ->", onto.Donation_001.candidateReceiver)