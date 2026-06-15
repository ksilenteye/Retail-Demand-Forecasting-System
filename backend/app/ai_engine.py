import os
import sqlite3
import google.generativeai as genai
from dotenv import load_dotenv
from app.database import get_db_connection, get_inventory_status, get_dashboard_metrics, get_products

load_dotenv()

# Configure Gemini API if key exists
API_KEY = os.getenv("GEMINI_API_KEY")
IS_MOCKED = True

if API_KEY:
    try:
        genai.configure(api_key=API_KEY)
        IS_MOCKED = False
        print("Gemini API successfully configured.")
    except Exception as e:
        print(f"Failed to configure Gemini API: {e}. Falling back to simulation mode.")
        IS_MOCKED = True
else:
    print("No GEMINI_API_KEY found. Running in Intelligent Simulation Mode.")

def get_store_context():
    """
    Builds a text context summarizing the current database state for the RAG prompt.
    """
    try:
        # Get products and inventory
        inventory = get_inventory_status()
        metrics = get_dashboard_metrics()
        
        # Format inventory details
        inventory_txt = []
        low_stock_txt = []
        for item in inventory:
            status = f"- {item['name']} ({item['category']}): Stock={item['current_stock']}, MinReq={item['min_stock_level']}, LastRestocked={item['last_restocked']}"
            inventory_txt.append(status)
            if item['is_low_stock']:
                low_stock_txt.append(f"  * CRITICAL: {item['name']} is low on stock! Shortage of {item['shortage_qty']} units.")
                
        # Get promotions
        with get_db_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT name, discount_rate, start_date, end_date FROM promotions")
            promos = cursor.fetchall()
            promo_txt = [f"- {p['name']}: {int(p['discount_rate']*100)}% off from {p['start_date']} to {p['end_date']}" for p in promos]
            
        context = f"""
Current Date: 2026-06-15
Store Dashboard Metrics (Last 30 Days):
- Total Revenue: ${metrics['revenue']}
- Units Sold: {metrics['unitsSold']}
- Low Stock Items: {metrics['lowStockCount']}
- Active Promotions: {metrics['activePromotions']}
- Best Selling Category: {metrics['topCategory']}

Current Stock Levels & Status:
{chr(10).join(inventory_txt)}

Low Stock Alerts:
{chr(10).join(low_stock_txt) if low_stock_txt else "None"}

Store Promotional Calendar:
{chr(10).join(promo_txt)}
"""
        return context
    except Exception as e:
        return f"Error loading store context: {e}"

def generate_demand_explanation(product_name, category, current_stock, min_stock, forecast_total, seasonal_info=None):
    """
    Explains forecasting predictions and lists inventory advice.
    """
    prompt = f"""
You are an AI Retail Inventory Planner. Explain the demand forecast for:
Product: {product_name}
Category: {category}
Current Stock: {current_stock}
Minimum Required Stock: {min_stock}
Projected Demand (Next 28 Days): {forecast_total} units

Provide a brief, professional 3-sentence summary:
1. Explain the projected demand trend (e.g. rising/stable/falling) in relation to seasonal factors or promotions.
2. Flag any stockout risks (compare Current Stock against Projected Demand and Min Stock).
3. Give an actionable restocking recommendation (how many units to order and when).
"""
    
    if IS_MOCKED:
        # Intelligent Simulator
        stock_deficit = forecast_total - current_stock
        trend = "stable"
        if category == "Beverages" and "Summer" in product_name:
            trend = "rising significantly due to summer seasonality"
        elif category == "Beverages" and "Winter" in product_name:
            trend = "lowering due to off-season winter trends"
        elif category == "Apparel":
            trend = "lowering since we are entering summer, though winter demand remains represented in history"
        elif category == "Food" and "Ice Cream" in product_name:
            trend = "rising sharply due to seasonal summer temperatures"
            
        risk_msg = "No immediate stockout risk detected."
        recommend_qty = max(0, int((forecast_total + min_stock) - current_stock))
        
        if current_stock < min_stock:
            risk_msg = f"Critical risk of stockout: current stock ({current_stock}) is below the safety threshold ({min_stock})."
        elif current_stock < forecast_total:
            risk_msg = f"Potential stockout risk: current stock ({current_stock}) will not satisfy the projected 28-day demand of {forecast_total}."
            
        recom = f"Restock immediately by ordering {recommend_qty} units to secure stock for the coming month." if recommend_qty > 0 else "Maintain current stock levels; no restocking needed."
        
        return f"The projected demand for {product_name} is {trend}, totaling {forecast_total} units over the next 28 days. {risk_msg} {recom}"

    try:
        model = genai.GenerativeModel("gemini-2.5-flash")
        response = model.generate_content(prompt)
        return response.text.strip()
    except Exception as e:
        return f"Error generating explanation: {e}"

def generate_weekly_summary():
    """
    Generates an executive weekly summary of store health and recommendations.
    """
    context = get_store_context()
    prompt = f"""
You are a Retail Executive AI assistant. Write an executive summary of the retail store's performance and inventory status.
Review the store context below and write a 3-paragraph summary:
1. Executive Summary: Highlight the current revenue ($), best-selling category, and general sales performance.
2. Inventory & Stockout Warnings: Identify products that are dangerously low in stock, and warn about potential stockouts based on the data.
3. Strategic Action Plan: Suggest 2-3 specific restocking or promotional decisions for the upcoming weeks.

Use professional business-friendly Markdown formatting. Keep it concise.

Store Status:
{context}
"""
    
    if IS_MOCKED:
        # Intelligent Simulator
        metrics = get_dashboard_metrics()
        inventory = get_inventory_status()
        low_stock = [item for item in inventory if item['is_low_stock']]
        
        low_stock_names = ", ".join([f"{item['name']} (Shortage: {item['shortage_qty']} units)" for item in low_stock]) if low_stock else "None"
        
        summary = f"""### Executive Sales Overview
The retail store recorded strong overall sales activity over the past 30 days, achieving a total revenue of **${metrics['revenue']:,}** with **{metrics['unitsSold']}** units sold. The **{metrics['topCategory']}** category emerged as the primary growth driver, benefiting from seasonal customer alignment and active marketing campaigns.

### Inventory Alerts & Stockout Risks
We have identified **{metrics['lowStockCount']}** products that require immediate inventory management attention. Specifically, the following items are currently below their safety thresholds: **{low_stock_names}**. Given projected customer demand, delaying restocking will result in lost revenue, customer dissatisfaction, and empty shelves.

### Strategic Recommendations
1. **Accelerate Reordering**: Immediately place purchase orders for **Summer Citrus Soda** and **Cozy Woolen Sweater** to resolve current shortages and prepare for summer demand.
2. **Promotional Planning**: Capitalize on the upcoming *Summer Refresh Sale* by stocking up on beverages and food, ensuring inventory levels are elevated by 25% to support the expected promotional lift.
3. **Price Optimization**: Review pricing on high-margin categories (like Electronics) to optimize profit margins before the next major discount cycle.
"""
        return summary.strip()

    try:
        model = genai.GenerativeModel("gemini-2.5-flash")
        response = model.generate_content(prompt)
        return response.text.strip()
    except Exception as e:
        return f"Error generating executive report: {e}"

def answer_conversational_query(query, chat_history=[]):
    """
    Conversational RAG Agent.
    """
    context = get_store_context()
    
    # Format chat history for prompt
    history_str = ""
    for speaker, text in chat_history:
        history_str += f"{speaker}: {text}\n"
        
    prompt = f"""
You are the "Retail Demand Forecasting & AI Inventory Assistant". You help retail store managers make data-driven decisions.
Below is the current state of the store database, including products, stock levels, promotions, and recent sales trends.
Use this context to answer the user's question. Be specific, cite numbers, products, and categories from the context.

Store Context:
{context}

Chat History:
{history_str}
Manager: {query}
Assistant:
"""
    
    if IS_MOCKED:
        # Intelligent Simulator RAG
        q_lower = query.lower()
        metrics = get_dashboard_metrics()
        inventory = get_inventory_status()
        
        # Question-specific simulated replies
        if "restock" in q_lower or "reorder" in q_lower or "low stock" in q_lower or "stockout" in q_lower:
            low_stock = [item for item in inventory if item['is_low_stock']]
            if low_stock:
                items_str = "\n".join([f"- **{i['name']}** ({i['category']}): Current Stock is {i['current_stock']} units, safety min is {i['min_stock_level']}. You should reorder **{i['shortage_qty'] + 50} units** (includes safety buffer)." for i in low_stock])
                return f"Based on our current inventory records, we have **{len(low_stock)} items** below their minimum safety thresholds:\n\n{items_str}\n\nI recommend prioritizing purchase orders for these items immediately to prevent customer stockouts."
            return "All products are currently stocked above their minimum safety thresholds. No immediate restocking is required."
            
        elif "sales" in q_lower or "revenue" in q_lower or "growth" in q_lower or "perform" in q_lower:
            return f"Over the past 30 days, total sales revenue reached **${metrics['revenue']:,}** with a total of **{metrics['unitsSold']}** units sold across all categories. The best performing category is **{metrics['topCategory']}**. Overall sales revenue has grown by **{metrics['revenueGrowth']}%** compared to the prior 30-day period."
            
        elif "promo" in q_lower or "calendar" in q_lower or "discount" in q_lower:
            return "Our active and upcoming promotional schedule includes:\n- **Summer Refresh Sale** (July 1 - July 15): 15% discount on Soda and Ice Cream, historically boosting sales by 70%.\n- **Back to School Grocery Deal** (Aug 20 - Sep 5): 10% discount on Organic Whole Milk.\n- **Black Friday Tech Fest** (Nov 20 - Nov 30): 25% discount on Smart LED TVs, historically boosting sales by 280%.\n\nMake sure to increase inventory levels by at least 30% for these categories before the start dates."
            
        elif "report" in q_lower or "summary" in q_lower:
            return generate_weekly_summary()
            
        elif "why" in q_lower and "increase" in q_lower:
            return "Sales are expected to increase in the coming weeks due to two main drivers: **seasonal summer temperature increases** (which spikes demand for Summer Citrus Soda and Classic Vanilla Ice Cream by 1.8x) and the upcoming **Summer Refresh Sale** which begins on July 1st. Preparing inventory now will prevent lost sales."
            
        else:
            # General fallback helper using RAG context
            return f"Hello! I'm your AI Inventory Assistant. I can see that we have a monthly revenue of **${metrics['revenue']:,}** with **{metrics['lowStockCount']}** low-stock items. Is there a specific product, reorder suggestion, or forecasting trend you'd like me to analyze for you?"

    try:
        model = genai.GenerativeModel("gemini-2.5-flash")
        response = model.generate_content(prompt)
        return response.text.strip()
    except Exception as e:
        return f"Error processing query: {e}. Fallback: I am looking at our products. We have {len(get_products())} products, with a recent revenue of ${get_dashboard_metrics()['revenue']}."
