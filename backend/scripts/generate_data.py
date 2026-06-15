import sqlite3
import pandas as pd
import numpy as np
from datetime import datetime, timedelta
import os

# Set random seed for reproducibility
np.random.seed(42)

DB_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "retail_data.db")

def create_schema(conn):
    cursor = conn.cursor()
    
    # Products table
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS products (
        id INTEGER PRIMARY KEY,
        name TEXT NOT NULL,
        category TEXT NOT NULL,
        price REAL NOT NULL,
        cost REAL NOT NULL,
        min_stock_level INTEGER NOT NULL
    )
    """)
    
    # Promotions table
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS promotions (
        id INTEGER PRIMARY KEY,
        name TEXT NOT NULL,
        discount_rate REAL NOT NULL,
        start_date TEXT NOT NULL,
        end_date TEXT NOT NULL
    )
    """)
    
    # Sales table
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS sales (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        date TEXT NOT NULL,
        product_id INTEGER NOT NULL,
        quantity INTEGER NOT NULL,
        price REAL NOT NULL,
        discount REAL NOT NULL,
        promotion_id INTEGER,
        FOREIGN KEY(product_id) REFERENCES products(id),
        FOREIGN KEY(promotion_id) REFERENCES promotions(id)
    )
    """)
    
    # Inventory table
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS inventory (
        product_id INTEGER PRIMARY KEY,
        current_stock INTEGER NOT NULL,
        last_restocked TEXT NOT NULL,
        FOREIGN KEY(product_id) REFERENCES products(id)
    )
    """)
    
    conn.commit()

def populate_products(conn):
    cursor = conn.cursor()
    products = [
        (1, "Summer Citrus Soda", "Beverages", 2.99, 0.80, 150),
        (2, "Winter Spice Cocoa", "Beverages", 3.49, 1.00, 100),
        (3, "Cozy Woolen Sweater", "Apparel", 45.00, 15.00, 40),
        (4, "Classic Vanilla Ice Cream", "Food", 5.99, 2.20, 80),
        (5, "Smart LED TV 4K", "Electronics", 399.99, 250.00, 15),
        (6, "Organic Whole Milk", "Groceries", 1.99, 0.90, 200)
    ]
    cursor.executemany("INSERT OR REPLACE INTO products VALUES (?, ?, ?, ?, ?, ?)", products)
    conn.commit()

def generate_promotions():
    promotions = []
    # Generate promotions for 2024, 2025, and 2026
    promo_id = 1
    for year in [2024, 2025, 2026]:
        promotions.extend([
            (promo_id, f"Summer Refresh Sale {year}", 0.15, f"{year}-07-01", f"{year}-07-15"),
            (promo_id + 1, f"Winter Warmth Promo {year}", 0.20, f"{year}-12-15", f"{year + (1 if year==2026 else 0)}-01-05" if year < 2026 else f"{year}-12-31"),
            (promo_id + 2, f"Black Friday Tech Fest {year}", 0.25, f"{year}-11-20", f"{year}-11-30"),
            (promo_id + 3, f"Back to School Grocery Deal {year}", 0.10, f"{year}-08-20", f"{year}-09-05")
        ])
        promo_id += 4
    return promotions

def populate_promotions(conn, promotions):
    cursor = conn.cursor()
    cursor.executemany("INSERT OR REPLACE INTO promotions VALUES (?, ?, ?, ?, ?)", promotions)
    conn.commit()

def is_holiday(date):
    # Standard holiday helper for US-like spikes
    month, day = date.month, date.day
    # Christmas
    if month == 12 and (23 <= day <= 25):
        return True, "Christmas"
    # New Year
    if (month == 12 and day == 31) or (month == 1 and day == 1):
        return True, "New Year"
    # Fourth of July
    if month == 7 and (3 <= day <= 5):
        return True, "4th of July"
    # Thanksgiving (approximate mid-November)
    if month == 11 and (22 <= day <= 26) and date.weekday() == 3:  # Thursday
        return True, "Thanksgiving"
    return False, None

def simulate_sales(conn, promotions):
    cursor = conn.cursor()
    start_date = datetime(2024, 1, 1)
    end_date = datetime(2026, 6, 15)  # Matches local time
    
    dates = []
    current = start_date
    while current <= end_date:
        dates.append(current)
        current += timedelta(days=1)
        
    products_meta = {
        1: {"base": 25, "season": "summer", "weekly_spike": [5, 6]},      # Soda: summer spike, weekends (Sat=5, Sun=6)
        2: {"base": 15, "season": "winter", "weekly_spike": [5, 6]},      # Cocoa: winter spike, weekends
        3: {"base": 8, "season": "winter_heavy", "weekly_spike": [5, 6]},  # Sweater: heavy winter, weekends
        4: {"base": 12, "season": "summer", "weekly_spike": [4, 5, 6]},    # Ice Cream: summer spike, Fri/Sat/Sun
        5: {"base": 1.5, "season": "flat", "weekly_spike": [4, 5]},        # TV: flat, Fri/Sat
        6: {"base": 45, "season": "flat", "weekly_spike": [5, 6]}          # Milk: flat, weekends
    }
    
    sales_data = []
    
    for date in dates:
        date_str = date.strftime("%Y-%m-%d")
        month = date.month
        dayofweek = date.weekday()
        
        # Check active promotion
        active_promo = None
        for promo in promotions:
            p_id, p_name, p_rate, p_start, p_end = promo
            if p_start <= date_str <= p_end:
                active_promo = promo
                break
                
        holiday_flag, holiday_name = is_holiday(date)
        
        for p_id, meta in products_meta.items():
            base = meta["base"]
            
            # 1. Seasonality Lift
            season_lift = 1.0
            if meta["season"] == "summer":
                # High in June-August, low in Dec-Feb
                if month in [6, 7, 8]:
                    season_lift = 1.8
                elif month in [12, 1, 2]:
                    season_lift = 0.4
            elif meta["season"] == "winter":
                # High in Dec-Feb, low in Jun-Aug
                if month in [12, 1, 2]:
                    season_lift = 2.2
                elif month in [6, 7, 8]:
                    season_lift = 0.3
            elif meta["season"] == "winter_heavy":
                # Sweaters spike hard in Oct-Jan, basically 0 in summer
                if month in [10, 11, 12, 1]:
                    season_lift = 3.0
                elif month in [5, 6, 7, 8]:
                    season_lift = 0.08
            
            # 2. Weekly Lift
            weekly_lift = 1.0
            if dayofweek in meta["weekly_spike"]:
                weekly_lift = 1.4 if p_id != 5 else 1.6
                
            # 3. Holiday Lift
            holiday_lift = 1.0
            if holiday_flag:
                if holiday_name == "Christmas":
                    holiday_lift = 2.0 if p_id != 3 else 1.2 # Sweaters bought before Xmas, beverages/food spikes during
                elif holiday_name == "4th of July":
                    holiday_lift = 2.2 if p_id in [1, 4] else 1.0 # Soda and Ice cream spike
                elif holiday_name == "Thanksgiving":
                    holiday_lift = 1.8 if p_id in [6, 4] else 1.0
                elif holiday_name == "New Year":
                    holiday_lift = 1.7 if p_id in [1, 4] else 0.8
            
            # 4. Promotion Lift & Discount
            promo_lift = 1.0
            discount = 0.0
            promo_id = None
            
            if active_promo:
                p_id_promo, p_name, p_rate, p_start, p_end = active_promo
                # Check if promo applies to product category
                applies = False
                if "Summer Refresh" in p_name and p_id in [1, 4]: # Soda, Ice cream
                    applies = True
                elif "Winter Warmth" in p_name and p_id in [2, 3]: # Cocoa, Sweater
                    applies = True
                elif "Black Friday" in p_name and p_id == 5: # TV
                    applies = True
                elif "Back to School" in p_name and p_id == 6: # Milk
                    applies = True
                    
                if applies:
                    promo_lift = 1.7 if p_id != 5 else 3.8 # TV goes crazy on BF
                    discount = p_rate
                    promo_id = p_id_promo
            
            # Calculate final lambda for Poisson distribution
            expected_quantity = base * season_lift * weekly_lift * holiday_lift * promo_lift
            
            # Add random fluctuations (Poisson distribution is appropriate for count data)
            quantity = np.random.poisson(expected_quantity)
            
            # Ensure at least 0
            quantity = max(0, quantity)
            
            # Fetch normal price
            cursor.execute("SELECT price FROM products WHERE id = ?", (p_id,))
            normal_price = cursor.fetchone()[0]
            
            # Final sold price
            final_price = round(normal_price * (1 - discount), 2)
            
            sales_data.append((
                date_str,
                p_id,
                quantity,
                final_price,
                round(normal_price * discount, 2),
                promo_id
            ))
            
    cursor.executemany("""
        INSERT INTO sales (date, product_id, quantity, price, discount, promotion_id)
        VALUES (?, ?, ?, ?, ?, ?)
    """, sales_data)
    conn.commit()

def populate_inventory(conn):
    cursor = conn.cursor()
    # Mock current stock (some low, some normal)
    inventory = [
        (1, 120, "2026-06-10"),  # Summer Citrus Soda: Min Stock 150 (Low Stock!)
        (2, 95, "2026-06-08"),   # Winter Spice Cocoa: Min Stock 100 (Slightly Low)
        (3, 12, "2026-06-05"),   # Cozy Woolen Sweater: Min Stock 40 (Low Stock!)
        (4, 90, "2026-06-12"),   # Classic Vanilla Ice Cream: Min Stock 80
        (5, 18, "2026-06-01"),   # Smart LED TV 4K: Min Stock 15
        (6, 220, "2026-06-14")   # Organic Whole Milk: Min Stock 200
    ]
    cursor.executemany("INSERT OR REPLACE INTO inventory VALUES (?, ?, ?)", inventory)
    conn.commit()

def main():
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    print(f"Creating database schema at: {DB_PATH}")
    create_schema(conn)
    
    print("Populating products...")
    populate_products(conn)
    
    print("Generating and populating promotions...")
    promotions = generate_promotions()
    populate_promotions(conn, promotions)
    
    print("Simulating historical sales data (2.5 years)...")
    simulate_sales(conn, promotions)
    
    print("Populating current inventory levels...")
    populate_inventory(conn)
    
    conn.close()
    print("Database generation completed successfully!")

if __name__ == "__main__":
    main()
