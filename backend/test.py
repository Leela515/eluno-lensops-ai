import pandas as pd

df = pd.read_csv("backend/data/historical_orders.csv")
print(df.columns.tolist())
print(df.head())