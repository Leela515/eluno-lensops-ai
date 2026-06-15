import pandas as pd

files = ["inventory", "orders", "order_status_history", "historical_orders"]

for file in files:
    df = pd.read_csv(f"backend/data/{file}.csv")
    print("\n" + file.upper())
    print(df.head())
    print("Shape", df.shape)