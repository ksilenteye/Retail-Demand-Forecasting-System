import sqlite3
import os
from datetime import datetime, timedelta

DB_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "retail_data.db")

def get_db_connection():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def get_products():
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM products")
        return [dict(row) for row in cursor.fetchall()]

def get_product_by_id(product_id):
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM products WHERE id = ?", (product_id,))
        row = cursor.fetchone()
        return dict(row) if row else None

def get_dashboard_metrics():
    with get_db_connection() as conn:
        cursor = conn.cursor()
        
        # We'll calculate metrics for the last 30 days of data (up to 2026-06-15)
        end_date = "2026-06-15"
        start_date = (datetime.strptime(end_date, "%Y-%m-%d") - timedelta(days=30)).strftime("%Y-%m-%d")
        
        # 1. Total revenue (last 30 days)
        cursor.execute("""
            SELECT SUM(quantity * price) as revenue, SUM(quantity) as units_sold
            FROM sales 
            WHERE date BETWEEN ? AND ?
        """, (start_date, end_date))
        row = cursor.fetchone()
        revenue = row['revenue'] or 0.0
        units_sold = row['units_sold'] or 0
        
        # 2. Total revenue (previous 30 days) for growth comparison
        prev_end_date = (datetime.strptime(start_date, "%Y-%m-%d") - timedelta(days=1)).strftime("%Y-%m-%d")
        prev_start_date = (datetime.strptime(prev_end_date, "%Y-%m-%d") - timedelta(days=30)).strftime("%Y-%m-%d")
        cursor.execute("""
            SELECT SUM(quantity * price) as revenue 
            FROM sales 
            WHERE date BETWEEN ? AND ?
        """, (prev_start_date, prev_end_date))
        prev_row = cursor.fetchone()
        prev_revenue = prev_row['revenue'] or 0.0
        revenue_growth = ((revenue - prev_revenue) / prev_revenue * 100) if prev_revenue > 0 else 0.0
        
        # 3. Low stock alert count
        cursor.execute("""
            SELECT COUNT(*) 
            FROM inventory i
            JOIN products p ON i.product_id = p.id
            WHERE i.current_stock < p.min_stock_level
        """)
        low_stock_count = cursor.fetchone()[0]
        
        # 4. Active promotions count
        cursor.execute("""
            SELECT COUNT(*) FROM promotions 
            WHERE start_date <= ? AND end_date >= ?
        """, (end_date, end_date))
        active_promos = cursor.fetchone()[0]
        
        # 5. Top selling category
        cursor.execute("""
            SELECT p.category, SUM(s.quantity) as total_qty
            FROM sales s
            JOIN products p ON s.product_id = p.id
            WHERE s.date BETWEEN ? AND ?
            GROUP BY p.category
            ORDER BY total_qty DESC
            LIMIT 1
        """, (start_date, end_date))
        top_cat_row = cursor.fetchone()
        top_category = top_cat_row['category'] if top_cat_row else "N/A"
        
        return {
            "revenue": round(revenue, 2),
            "revenueGrowth": round(revenue_growth, 1),
            "unitsSold": units_sold,
            "lowStockCount": low_stock_count,
            "activePromotions": active_promos,
            "topCategory": top_category
        }

def get_historical_sales(product_id, limit_days=365):
    with get_db_connection() as conn:
        cursor = conn.cursor()
        # Find max date in DB
        cursor.execute("SELECT MAX(date) FROM sales")
        max_date_str = cursor.fetchone()[0] or "2026-06-15"
        
        start_date = (datetime.strptime(max_date_str, "%Y-%m-%d") - timedelta(days=limit_days)).strftime("%Y-%m-%d")
        
        cursor.execute("""
            SELECT s.date, s.quantity, s.price, s.discount, s.promotion_id, p.name as promo_name
            FROM sales s
            LEFT JOIN promotions p ON s.promotion_id = p.id
            WHERE s.product_id = ? AND s.date BETWEEN ? AND ?
            ORDER BY s.date ASC
        """, (product_id, start_date, max_date_str))
        
        return [dict(row) for row in cursor.fetchall()]

def get_inventory_status():
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT p.id, p.name, p.category, p.price, p.min_stock_level, 
                   i.current_stock, i.last_restocked
            FROM products p
            JOIN inventory i ON p.id = i.product_id
        """)
        rows = cursor.fetchall()
        
        inventory_list = []
        for row in rows:
            d = dict(row)
            d["is_low_stock"] = d["current_stock"] < d["min_stock_level"]
            d["shortage_qty"] = max(0, d["min_stock_level"] - d["current_stock"])
            inventory_list.append(d)
        return inventory_list

def get_promotions():
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM promotions ORDER BY start_date DESC")
        return [dict(row) for row in cursor.fetchall()]
