import pandas as pd
import numpy as np
from datetime import datetime, timedelta
import sqlite3
from sklearn.ensemble import RandomForestRegressor
from sklearn.metrics import mean_absolute_error, root_mean_squared_error
import os

from app.database import get_db_connection, get_product_by_id

# US-style holiday list for feature engineering
def get_holiday_flag(date):
    month, day = date.month, date.day
    if month == 12 and (23 <= day <= 25): return 1
    if (month == 12 and day == 31) or (month == 1 and day == 1): return 1
    if month == 7 and (3 <= day <= 5): return 1
    if month == 11 and (22 <= day <= 26) and date.weekday() == 3: return 1
    return 0

def prepare_features(df):
    """
    Given a dataframe of date and quantity, construct features for forecasting.
    Includes: calendar features, lags (7, 14, 21, 28), and rolling means.
    """
    df = df.copy()
    df['date'] = pd.to_datetime(df['date'])
    df = df.sort_values('date').reset_index(drop=True)
    
    # Calendar features
    df['month'] = df['date'].dt.month
    df['dayofweek'] = df['date'].dt.weekday
    df['day'] = df['date'].dt.day
    df['is_weekend'] = df['dayofweek'].isin([5, 6]).astype(int)
    df['is_holiday'] = df['date'].apply(get_holiday_flag)
    
    # Lags
    df['lag_7'] = df['quantity'].shift(7)
    df['lag_14'] = df['quantity'].shift(14)
    df['lag_21'] = df['quantity'].shift(21)
    df['lag_28'] = df['quantity'].shift(28)
    
    # Rolling averages (using lag_7 to avoid data leakage during multi-step forecasting)
    df['rolling_mean_7'] = df['lag_7'].rolling(window=7).mean()
    df['rolling_mean_14'] = df['lag_7'].rolling(window=14).mean()
    
    # Drop rows with NaN due to shift/rolling
    df = df.dropna().reset_index(drop=True)
    
    return df

def train_forecast_model(product_id):
    """
    Train a Random Forest forecasting model for a specific product.
    Performs chronological train/validation split (validation on last 28 days of data).
    Returns the trained model, feature columns, validation metrics, and baseline metrics.
    """
    with get_db_connection() as conn:
        df = pd.read_sql_query("""
            SELECT date, quantity, price, discount, 
                   CASE WHEN promotion_id IS NOT NULL THEN 1 ELSE 0 END as is_promotion
            FROM sales
            WHERE product_id = ?
            ORDER BY date ASC
        """, conn, params=(product_id,))
        
    if len(df) < 60:
        raise ValueError(f"Insufficient data to train model for product {product_id}")
        
    # Build lag and calendar features
    df_feat = prepare_features(df)
    
    # Define features and target
    feature_cols = [
        'month', 'dayofweek', 'is_weekend', 'is_holiday', 'price', 'discount', 'is_promotion',
        'lag_7', 'lag_14', 'lag_21', 'lag_28', 'rolling_mean_7', 'rolling_mean_14'
    ]
    target_col = 'quantity'
    
    # Chronological Split: validation on last 28 days
    split_idx = len(df_feat) - 28
    train_df = df_feat.iloc[:split_idx]
    val_df = df_feat.iloc[split_idx:]
    
    X_train, y_train = train_df[feature_cols], train_df[target_col]
    X_val, y_val = val_df[feature_cols], val_df[target_col]
    
    # Model: Random Forest
    model = RandomForestRegressor(n_estimators=50, max_depth=8, random_state=42)
    model.fit(X_train, y_train)
    
    # Validation Predictions
    y_pred = model.predict(X_val)
    # Naive baseline: repeat lag_7
    y_baseline = val_df['lag_7'].values
    
    # Evaluation Metrics
    mae = mean_absolute_error(y_val, y_pred)
    rmse = root_mean_squared_error(y_val, y_pred)
    val_sum = y_val.sum()
    wape = (np.abs(y_val - y_pred).sum() / val_sum * 100) if val_sum > 0 else 0.0
    
    base_mae = mean_absolute_error(y_val, y_baseline)
    base_rmse = root_mean_squared_error(y_val, y_baseline)
    base_wape = (np.abs(y_val - y_baseline).sum() / val_sum * 100) if val_sum > 0 else 0.0
    
    metrics = {
        "mae": round(float(mae), 2),
        "rmse": round(float(rmse), 2),
        "wape": round(float(wape), 2)
    }
    
    baseline_metrics = {
        "mae": round(float(base_mae), 2),
        "rmse": round(float(base_rmse), 2),
        "wape": round(float(base_wape), 2)
    }
    
    # Retrain on full dataset for final predictions
    final_model = RandomForestRegressor(n_estimators=50, max_depth=8, random_state=42)
    final_model.fit(df_feat[feature_cols], df_feat[target_col])
    
    return final_model, feature_cols, metrics, baseline_metrics

def predict_demand(product_id, price_multiplier=1.0, promo_discount=0.0):
    """
    Predict daily product demand for the next 28 days (2026-06-16 to 2026-07-13).
    Supports What-If scenario parameter adjustments.
    Returns: list of dicts with date, expected demand, price, and active promotion label.
    """
    # 1. Fetch product data
    product = get_product_by_id(product_id)
    if not product:
        return []
        
    base_price = product["price"]
    final_price = round(base_price * price_multiplier * (1.0 - promo_discount), 2)
    is_promo = 1 if promo_discount > 0 else 0
    discount_val = round(base_price * price_multiplier * promo_discount, 2)
    
    # 2. Get trained model
    model, feature_cols, metrics, baseline_metrics = train_forecast_model(product_id)
    
    # 3. Get recent sales data (at least 60 days to compute lag/rolling features)
    with get_db_connection() as conn:
        df_hist = pd.read_sql_query("""
            SELECT date, quantity, price, discount, 
                   CASE WHEN promotion_id IS NOT NULL THEN 1 ELSE 0 END as is_promotion
            FROM sales
            WHERE product_id = ?
            ORDER BY date DESC
            LIMIT 90
        """, conn, params=(product_id,))
    
    # Reverse to chronological order
    df_hist = df_hist.iloc[::-1].reset_index(drop=True)
    df_hist['date'] = pd.to_datetime(df_hist['date'])
    
    # Create the future dates list (28 days)
    start_date = datetime(2026, 6, 16)
    future_dates = [start_date + timedelta(days=i) for i in range(28)]
    
    # Prepare a sliding window dataframe containing history and future predictions
    # We will append future rows day by day and compute features dynamically
    working_df = df_hist[['date', 'quantity', 'price', 'discount', 'is_promotion']].copy()
    
    predictions = []
    
    for fut_date in future_dates:
        # Create a new row for the future date with user-controlled features
        new_row = pd.DataFrame([{
            'date': fut_date,
            'quantity': 0, # Placeholder, to be predicted
            'price': final_price,
            'discount': discount_val,
            'is_promotion': is_promo
        }])
        
        # Temp append to compute lag features
        temp_df = pd.concat([working_df, new_row], ignore_index=True)
        
        # Compute lags and rolling means for the last row
        # 1. Lags
        lag_7 = temp_df.iloc[-1 - 7]['quantity']
        lag_14 = temp_df.iloc[-1 - 14]['quantity']
        lag_21 = temp_df.iloc[-1 - 21]['quantity']
        lag_28 = temp_df.iloc[-1 - 28]['quantity']
        
        # 2. Rolling means (lag-based)
        # rolling_mean_7 of lag_7 is the mean of quantities from (t-7) to (t-13)
        rolling_7_vals = temp_df.iloc[-7-7 : -7]['quantity']
        rolling_14_vals = temp_df.iloc[-14-7 : -7]['quantity']
        
        rolling_mean_7 = rolling_7_vals.mean()
        rolling_mean_14 = rolling_14_vals.mean()
        
        # Calendar features
        month = fut_date.month
        dayofweek = fut_date.weekday()
        day = fut_date.day
        is_weekend = 1 if dayofweek in [5, 6] else 0
        is_holiday = get_holiday_flag(fut_date)
        
        # Assemble feature dict matching model expectations
        feature_dict = {
            'month': month,
            'dayofweek': dayofweek,
            'is_weekend': is_weekend,
            'is_holiday': is_holiday,
            'price': final_price,
            'discount': discount_val,
            'is_promotion': is_promo,
            'lag_7': lag_7,
            'lag_14': lag_14,
            'lag_21': lag_21,
            'lag_28': lag_28,
            'rolling_mean_7': rolling_mean_7,
            'rolling_mean_14': rolling_mean_14
        }
        
        # Predict using RandomForest
        X_pred = pd.DataFrame([feature_dict])[feature_cols]
        predicted_qty = model.predict(X_pred)[0]
        
        # Apply Price Elasticity Adjustment for What-If Scenarios
        # Traditional Random Forest might not extrapolate price changes outside the training distribution well.
        # We apply a classic economic elasticity model to refine the prediction.
        # Elasticity values by category: Groceries = -0.8, Beverages = -1.2, Food = -1.0, Apparel = -1.5, Electronics = -2.2
        category_elasticities = {
            "Groceries": -0.8,
            "Beverages": -1.2,
            "Food": -1.0,
            "Apparel": -1.5,
            "Electronics": -2.2
        }
        elasticity = category_elasticities.get(product["category"], -1.2)
        
        # price_change % = (final_price - base_price) / base_price
        price_pct_change = (final_price - base_price) / base_price
        
        # Demand lift from elasticity = 1 + (elasticity * price_pct_change)
        elasticity_lift = 1.0 + (elasticity * price_pct_change)
        elasticity_lift = max(0.2, elasticity_lift) # Prevent negative or near-zero demand
        
        adjusted_qty = predicted_qty * elasticity_lift
        
        # Ensure non-negative and round
        final_qty = max(0, int(round(adjusted_qty)))
        
        # Update quantity in the row for future iterations
        new_row.loc[0, 'quantity'] = final_qty
        
        # Append to our permanent working dataframe
        working_df = pd.concat([working_df, new_row], ignore_index=True)
        
        predictions.append({
            "date": fut_date.strftime("%Y-%m-%d"),
            "demand": final_qty,
            "price": final_price,
            "discount": discount_val,
            "is_promotion": is_promo,
            "is_weekend": bool(is_weekend),
            "is_holiday": bool(is_holiday)
        })
        
    return {
        "predictions": predictions,
        "metrics": metrics,
        "baseline": baseline_metrics
    }
