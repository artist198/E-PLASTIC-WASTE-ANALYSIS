import pandas as pd

# Load the E-Plastic Waste dataset
df = pd.read_csv("data/e_plastic_waste.csv")

# Display the complete dataset
print("E-PLASTIC WASTE DATA")
print(df)
import pandas as pd

# Load the dataset
df = pd.read_csv("data/e_plastic_waste.csv")

# Display the complete dataset
print("E-PLASTIC WASTE DATA")
print(df)

# Display first 5 records
print("\nFIRST 5 RECORDS")
print(df.head())
import pandas as pd

# Load the dataset
df = pd.read_csv("data/e_plastic_waste.csv")

# Display the complete dataset
print("E-PLASTIC WASTE DATA")
print(df)

# Display first 5 records
print("\nFIRST 5 RECORDS")
print(df.head())

# Display dataset information
print("\nDATASET INFORMATION")
print(df.info())
print("\nMISSING VALUES")
print(df.isnull().sum())
print("\nSTATISTICAL ANALYSIS")
print(df.describe())
import pandas as pd

# Load the dataset
df = pd.read_csv("data/e_plastic_waste.csv")

# Display the complete dataset
print("E-PLASTIC WASTE DATA")
print(df)

# Display first 5 records
print("\nFIRST 5 RECORDS")
print(df.head())

# Display dataset information
print("\nDATASET INFORMATION")
print(df.info())

# Check missing values
print("\nMISSING VALUES")
print(df.isnull().sum())

# Statistical analysis
print("\nSTATISTICAL ANALYSIS")
print(df.describe())
# Check duplicate records
print("\nDUPLICATE RECORDS")
print(df.duplicated().sum())
import pandas as pd

# Load the dataset
df = pd.read_csv("data/e_plastic_waste.csv")

# Display the complete dataset
print("E-PLASTIC WASTE DATA")
print(df)

# Display first 5 records
print("\nFIRST 5 RECORDS")
print(df.head())

# Display dataset information
print("\nDATASET INFORMATION")
print(df.info())

# Check missing values
print("\nMISSING VALUES")
print(df.isnull().sum())

# Statistical analysis
print("\nSTATISTICAL ANALYSIS")
print(df.describe())

# Check duplicate records
print("\nDUPLICATE RECORDS")
print(df.duplicated().sum())
print("\nCHECKING NEGATIVE VALUES")

print("Negative E-Waste:",
      (df["E_Waste_Generated_Tons"] < 0).sum())

print("Negative Plastic Waste:",
      (df["Plastic_Waste_Tons"] < 0).sum())

print("Negative Recycled Waste:",
      (df["Recycled_Tons"] < 0).sum())

print("Negative Landfilled Waste:",
      (df["Landfilled_Tons"] < 0).sum())
df = df.drop_duplicates()
# Remove duplicate records
df = df.drop_duplicates()

print("\nDATA AFTER REMOVING DUPLICATES")
print(df)
# Handle missing numeric values
numeric_columns = [
    "E_Waste_Generated_Tons",
    "Plastic_Waste_Tons",
    "Recycled_Tons",
    "Landfilled_Tons"
]

for column in numeric_columns:
    df[column] = df[column].fillna(0)
    df.to_csv(
    "data/cleaned_e_plastic_waste.csv",
    index=False
)

print("\nCleaned dataset saved successfully.")
total_plastic = df["Plastic_Waste_Tons"].sum()

print("\nTOTAL PLASTIC WASTE")
print(total_plastic, "tons")
total_recycled = df["Recycled_Tons"].sum()

print("\nTOTAL RECYCLED WASTE")
print(total_recycled, "tons")
total_landfilled = df["Landfilled_Tons"].sum()

print("\nTOTAL LANDFILLED WASTE")
print(total_landfilled, "tons")
recycling_percentage = (
    total_recycled / total_plastic
) * 100

print("\nOVERALL RECYCLING PERCENTAGE")
print(round(recycling_percentage, 2), "%")
highest_waste_row = df.loc[
    df["Plastic_Waste_Tons"].idxmax()
]

print("\nYEAR WITH HIGHEST PLASTIC WASTE")
print(
    highest_waste_row["Year"]
)

print(
    "Plastic Waste:",
    highest_waste_row["Plastic_Waste_Tons"],
    "tons"
)
lowest_waste_row = df.loc[
    df["Plastic_Waste_Tons"].idxmin()
]

print("\nYEAR WITH LOWEST PLASTIC WASTE")
print(
    lowest_waste_row["Year"]
)

print(
    "Plastic Waste:",
    lowest_waste_row["Plastic_Waste_Tons"],
    "tons"
)
df["Growth_Percentage"] = (
    df["Plastic_Waste_Tons"]
    .pct_change()
    * 100
)

print("\nYEARLY PLASTIC WASTE GROWTH")

print(
    df[
        [
            "Year",
            "Plastic_Waste_Tons",
            "Growth_Percentage"
        ]
    ]
)