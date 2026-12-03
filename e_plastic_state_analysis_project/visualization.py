import pandas as pd
import matplotlib.pyplot as plt

# Load cleaned dataset
df = pd.read_csv("data/cleaned_e_plastic_waste.csv")

# Create E-Plastic Waste Growth Chart
plt.figure(figsize=(10, 6))

plt.plot(
    df["Year"],
    df["Plastic_Waste_Tons"],
    marker="o"
)

plt.title("Growth of E-Plastic Waste")
plt.xlabel("Year")
plt.ylabel("Plastic Waste (Tons)")

plt.grid(True)

plt.tight_layout()

plt.savefig(
    "static/images/plastic_waste_growth.png"
)

plt.show()

# Recycling vs Landfill Chart

plt.figure(figsize=(10, 6))

plt.plot(
    df["Year"],
    df["Recycled_Tons"],
    marker="o",
    label="Recycled Waste"
)

plt.plot(
    df["Year"],
    df["Landfilled_Tons"],
    marker="o",
    label="Landfilled Waste"
)

plt.title("Recycled vs Landfilled E-Plastic Waste")

plt.xlabel("Year")
plt.ylabel("Waste (Tons)")

plt.legend()

plt.grid(True)

plt.tight_layout()

plt.savefig(
    "static/images/recycling_vs_landfill.png"
)

plt.show()

# E-Waste vs Plastic Waste Chart

plt.figure(figsize=(10, 6))

plt.plot(
    df["Year"],
    df["E_Waste_Generated_Tons"],
    marker="o",
    label="Total E-Waste"
)

plt.plot(
    df["Year"],
    df["Plastic_Waste_Tons"],
    marker="o",
    label="Plastic Waste"
)

plt.title("E-Waste vs E-Plastic Waste")

plt.xlabel("Year")
plt.ylabel("Waste (Tons)")

plt.legend()

plt.grid(True)

plt.tight_layout()

plt.savefig(
    "static/images/ewaste_vs_plastic.png"
)

plt.show()
# E-Waste vs Plastic Waste Chart

plt.figure(figsize=(10, 6))

plt.plot(
    df["Year"],
    df["E_Waste_Generated_Tons"],
    marker="o",
    label="Total E-Waste"
)

plt.plot(
    df["Year"],
    df["Plastic_Waste_Tons"],
    marker="o",
    label="Plastic Waste"
)

plt.title("E-Waste vs E-Plastic Waste")

plt.xlabel("Year")
plt.ylabel("Waste (Tons)")

plt.legend()

plt.grid(True)

plt.tight_layout()

plt.savefig(
    "static/images/ewaste_vs_plastic.png"
)

plt.show()
recycling_rate = (
    total_recycled / total_plastic
) * 100

print(
    "Recycling Rate:",
    round(recycling_rate, 2),
    "%"
)