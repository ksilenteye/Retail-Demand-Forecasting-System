import pandas as pd
import numpy as np
import sqlite3
import os
from app.database import get_db_connection
from app.forecasting import get_holiday_flag

def get_seasonal_analysis(product_id):
    """
    Computes seasonality metrics for a product, including:
    1. Day-of-week demand profile
    2. Monthly seasonal index
    3. Holiday lifts (multipliers)
    4. Promotional lift (multiplier)
    """
    with get_db_connection() as conn:
        df = pd.read_sql_query("""
            SELECT date, quantity, price, discount, 
                   CASE WHEN promotion_id IS NOT NULL THEN 1 ELSE 0 END as is_promotion
            FROM sales
            WHERE product_id = ?
            ORDER BY date ASC
        """, conn, params=(product_id,))
        
    if df.empty:
        return {}
        
    df['date'] = pd.to_datetime(df['date'])
    df['day_name'] = df['date'].dt.day_name()
    df['dayofweek'] = df['date'].dt.weekday
    df['month_name'] = df['date'].dt.strftime('%b')
    df['month'] = df['date'].dt.month
    df['is_holiday'] = df['date'].apply(get_holiday_flag)
    
    # 1. Day of Week averages
    dow_df = df.groupby(['dayofweek', 'day_name'])['quantity'].mean().reset_index()
    dow_df = dow_df.sort_values('dayofweek')
    day_profile = [{"day": row['day_name'], "avg_sales": round(float(row['quantity']), 2)} for _, row in dow_df.iterrows()]
    
    # 2. Monthly averages (Seasonality Index)
    # We'll normalize monthly average sales by overall average sales to get a seasonal index
    overall_mean = df['quantity'].mean()
    monthly_df = df.groupby(['month', 'month_name'])['quantity'].mean().reset_index()
    monthly_df = monthly_df.sort_values('month')
    
    monthly_profile = []
    for _, row in monthly_df.iterrows():
        avg_q = row['quantity']
        index = (avg_q / overall_mean) if overall_mean > 0 else 1.0
        monthly_profile.append({
            "month": row['month_name'],
            "avg_sales": round(float(avg_q), 2),
            "seasonal_index": round(float(index), 2)
        })
        
    # 3. Holiday Lifts
    # Determine which holidays occurred
    # We will identify specific holiday periods and calculate their averages vs. baseline non-holiday days.
    # Christmas: Dec 23-25
    # July 4th: July 3-5
    # New Year: Dec 31 & Jan 1
    # Thanksgiving: Nov (approximate Thanksgiving days)
    def categorize_holiday(dt):
        m, d = dt.month, dt.day
        if m == 12 and (23 <= d <= 25): return "Christmas"
        if m == 7 and (3 <= d <= 5): return "4th of July"
        if (m == 12 and d == 31) or (m == 1 and d == 1): return "New Year"
        if m == 11 and (22 <= d <= 26) and dt.weekday() == 3: return "Thanksgiving"
        return None

    df['holiday_name'] = df['date'].apply(categorize_holiday)
    
    # Baseline: average sales on normal days (non-holiday, non-promo)
    baseline_df = df[(df['is_holiday'] == 0) & (df['is_promotion'] == 0)]
    baseline_avg = baseline_df['quantity'].mean() if not baseline_df.empty else overall_mean
    if baseline_avg == 0: baseline_avg = 1.0
    
    holiday_lifts = []
    holidays = ["Christmas", "4th of July", "Thanksgiving", "New Year"]
    for h in holidays:
        h_df = df[df['holiday_name'] == h]
        if not h_df.empty:
            h_avg = h_df['quantity'].mean()
            lift = h_avg / baseline_avg
            holiday_lifts.append({
                "holiday": h,
                "avg_sales": round(float(h_avg), 2),
                "lift_multiplier": round(float(lift), 2)
            })
        else:
            holiday_lifts.append({
                "holiday": h,
                "avg_sales": 0.0,
                "lift_multiplier": 1.0
            })
            
    # 4. Promotional Lift
    promo_df = df[df['is_promotion'] == 1]
    non_promo_df = df[df['is_promotion'] == 0]
    
    promo_avg = promo_df['quantity'].mean() if not promo_df.empty else 0.0
    non_promo_avg = non_promo_df['quantity'].mean() if not non_promo_df.empty else baseline_avg
    
    promo_lift = (promo_avg / non_promo_avg) if non_promo_avg > 0 else 1.0
    
    return {
        "day_of_week_profile": day_profile,
        "monthly_profile": monthly_profile,
        "holiday_lifts": holiday_lifts,
        "promo_lift": {
            "avg_sales_promo": round(float(promo_avg), 2),
            "avg_sales_normal": round(float(non_promo_avg), 2),
            "lift_multiplier": round(float(promo_lift), 2)
        }
    }
