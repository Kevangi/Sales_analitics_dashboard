import pandas as pd
import numpy as np
from sqlalchemy import create_engine, text
import os
from datetime import datetime

INPUT_CSV = "../data/train.csv"
SQLITE_DB_PATH = "../data/warehouse.db"
ENGINE_URL = f"sqlite:///{SQLITE_DB_PATH}" 

def read_data(path) :
    try:
        df = pd.read_csv(path, parse_dates=False, low_memory=False)
    except UnicodeDecodeError:
        df = pd.read_csv(path, encoding="latin-1", low_memory=False)
    except Exception as e:
        try:
            df = pd.read_csv(path, sep=';', encoding="utf-8", low_memory=False)
        except Exception:
            raise e
    return df

def clean_and_standardize(df):
    # make an explicit copy to avoid SettingWithCopyWarning later
    df = df.copy()

    # Trim whitespace from column names
    df.columns = df.columns.str.strip()

    # Parse dates (robust)
    for col in ["Order Date", "Ship Date"]:
        if col in df.columns:
            df.loc[:, col] = pd.to_datetime(df[col], errors="coerce")

    # Trim string columns safely using .loc
    str_cols = df.select_dtypes(include="object").columns
    for c in str_cols:
        df.loc[:, c] = df[c].astype(str).str.strip()

    # Sales numeric cleanup — use raw string for regex
    if "Sales" in df.columns:
        df.loc[:, "Sales"] = pd.to_numeric(
            df["Sales"].replace(r'[\$,]', '', regex=True),
            errors="coerce"
        ).fillna(0.0)

    # Ensure Quantity exists and numeric
    if "Quantity" in df.columns:
        df.loc[:, "Quantity"] = pd.to_numeric(df["Quantity"], errors="coerce").fillna(0).astype(int)

    # Drop duplicates (based on Order ID + Product ID if present)
    subset = ["Order ID", "Product ID"] if set(["Order ID","Product ID"]).issubset(df.columns) else None
    df = df.drop_duplicates(subset=subset)

    # Fill missing postal codes as pandas string dtype using .loc
    # Safe replacement for Postal Code that avoids dtype/block warnings
    if "Postal Code" in df.columns:
        # 1) convert to python string, then to pandas StringDtype
        pc = df["Postal Code"].fillna("").astype(str).astype("string")
        # 2) drop old column and re-attach new column via concat (forces new blocks)
        df = pd.concat([df.drop(columns=["Postal Code"]), pc.rename("Postal Code")], axis=1)

    return df

def build_fact_sales(df, dim_date):
    fact = df.copy()

    # 1. Parse Order Date and Ship Date
    fact['Order Date'] = pd.to_datetime(fact.get('Order Date'), errors='coerce')
    fact['Ship Date'] = pd.to_datetime(fact.get('Ship Date'), errors='coerce')

    # 2. Create EventDate:
    #    - If Order Date exists → use it
    #    - else if Ship Date exists → use it
    #    - else use DEFAULT (2000-01-01)
    fact['EventDate'] = fact['Order Date'].fillna(fact['Ship Date'])
    fact['EventDate'] = fact['EventDate'].fillna(pd.Timestamp("2000-01-01"))

    # 3. Convert EventDate → DateKey (YYYYMMDD integer)
    fact['DateKey'] = fact['EventDate'].dt.strftime('%Y%m%d').astype('int64')

    # 4. Keep necessary fact columns
    keep = [
        "Order ID",
        "Product ID",
        "Customer ID",
        "DateKey",
        "Ship Date",
        "Ship Mode",
        "Sales"
    ]
    keep_cols = [c for c in keep if c in fact.columns]
    fact = fact[keep_cols].copy()

    # 5. Clean Sales
    if 'Sales' in fact.columns:
        fact['Sales'] = pd.to_numeric(
            fact['Sales'].replace(r'[\$,]', '', regex=True),
            errors='coerce'
        ).fillna(0.0)

    return fact

def build_dim_date(df, date_col="Order Date") :
    dates = pd.DataFrame({"Date" : pd.to_datetime(df[date_col]).dt.normalize().dropna().unique()})     
    dates = dates.sort_values("Date").reset_index(drop=True)
    dates["DateKey"] = dates["Date"].dt.strftime("%y%m%d").astype(int)
    dates["Year"] = dates["Date"].dt.year
    dates["Quarter"] = dates["Date"].dt.quarter
    dates["Month"] = dates["Date"].dt.month   
    dates["MonthName"] = dates["Date"].dt.strftime("%B")
    dates["DayOfWeek"] = dates["Date"].dt.day_name()  
    return dates[["DateKey","Date","Year","Quarter","Month","MonthName","DayOfWeek"]]

def build_dim_product(df) :
    cols = ["Product ID","Category","Sub-Category","Product Name"]
    present = [c for c in cols if c in df.columns]
    dim = df[present].drop_duplicates(subset=["Product ID"]).copy()
    return dim

def build_dim_customer(df) :
    cols = ["Customer ID","Customer Name","Segment"]
    present = [c for c in cols if c in df.columns]
    dim = df[present].drop_duplicates(subset=["Customer ID"]).copy()
    return dim

def build_dim_region(df) :
    cols = ["Postal Code","City","State","Country","Region"]
    present = [c for c in cols if c in df.columns]
    dim = df[present].drop_duplicates().copy()
    if "Postal Code" in dim.columns:
        dim["Postal Code"] = dim["Postal Code"].astype(str)
    return dim



def write_to_sql(df_dict, engine_url=ENGINE_URL) :
    engine = create_engine(engine_url, echo=False)
    with engine.begin() as conn :
        for table_name, df in df_dict.items() :
            df.to_sql(table_name, conn, if_exists="replace", index=False)
    print("Data written to DB:", engine_url)

def main() :
    print("Reading data...")
    df = read_data(INPUT_CSV)
    print("Raw rows:", len(df))
    df = clean_and_standardize(df)
    print("After clean rows:", len(df))

    dim_date = build_dim_date(df)
    dim_product = build_dim_product(df)
    dim_customer = build_dim_customer(df)
    dim_region = build_dim_region(df)
    fact_sales = build_fact_sales(df, dim_date)

    os.makedirs(os.path.dirname(SQLITE_DB_PATH), exist_ok=True)
    df_dict = {
        "DimDate": dim_date,
        "DimProduct": dim_product,
        "DimCustomer": dim_customer,
        "DimRegion": dim_region,
        "FactSales": fact_sales
    }
    write_to_sql(df_dict)
    print("ETL complete.")

if __name__ == "__main__" :
    main()