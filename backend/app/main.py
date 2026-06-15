from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from typing import List, Optional, Tuple
import os

from app.database import (
    get_dashboard_metrics,
    get_products,
    get_product_by_id,
    get_historical_sales,
    get_inventory_status,
    get_promotions
)
from app.forecasting import predict_demand
from app.analysis import get_seasonal_analysis
from app.ai_engine import (
    generate_demand_explanation,
    generate_weekly_summary,
    answer_conversational_query
)

app = FastAPI(title="Retail Demand Forecasting & AI Inventory Assistant API")

# Configure CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # For local development, allow all origins
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

class ChatMessage(BaseModel):
    role: str  # 'manager' or 'assistant'
    content: str

class ChatRequest(BaseModel):
    query: str
    chat_history: Optional[List[ChatMessage]] = []

@app.get("/api/dashboard-metrics")
def api_dashboard_metrics():
    try:
        return get_dashboard_metrics()
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/api/products")
def api_products():
    try:
        return get_products()
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/api/historical/{product_id}")
def api_historical_sales(product_id: int, limit_days: int = 365):
    try:
        return get_historical_sales(product_id, limit_days)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/api/forecast/{product_id}")
def api_forecast(
    product_id: int,
    price_multiplier: float = Query(1.0, ge=0.5, le=2.0),
    promo_discount: float = Query(0.0, ge=0.0, le=0.9)
):
    try:
        return predict_demand(product_id, price_multiplier, promo_discount)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/api/seasonality/{product_id}")
def api_seasonality(product_id: int):
    try:
        return get_seasonal_analysis(product_id)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/api/reorder-recommendations")
def api_reorder_recommendations():
    try:
        inventory = get_inventory_status()
        recommendations = []
        
        for item in inventory:
            p_id = item["id"]
            # Predict demand for 28 days with baseline settings (price_multiplier=1.0, promo_discount=0.0)
            forecast_res = predict_demand(p_id, 1.0, 0.0)
            predictions = forecast_res["predictions"]
            forecast_total = sum(p["demand"] for p in predictions)
            
            # Restocking logic
            current_stock = item["current_stock"]
            min_stock = item["min_stock_level"]
            
            reorder_qty = max(0, (forecast_total + min_stock) - current_stock)
            
            # Only include recommendations if there is some reordering needed, or if it is low stock
            # (To be complete, let's include all items but mark the reorder status)
            explanation = generate_demand_explanation(
                item["name"], 
                item["category"], 
                current_stock, 
                min_stock, 
                forecast_total
            )
            
            recommendations.append({
                "product_id": p_id,
                "name": item["name"],
                "category": item["category"],
                "current_stock": current_stock,
                "min_stock_level": min_stock,
                "forecasted_demand_28d": forecast_total,
                "reorder_quantity": reorder_qty,
                "is_low_stock": item["is_low_stock"],
                "needs_reorder": reorder_qty > 0,
                "ai_explanation": explanation
            })
            
        return recommendations
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/api/chat")
def api_chat(req: ChatRequest):
    try:
        # Convert pydantic history schema to list of tuples
        history_tuples = []
        if req.chat_history:
            for msg in req.chat_history:
                # Map 'manager' -> 'Manager' and 'assistant' -> 'Assistant'
                role = "Manager" if msg.role == "manager" else "Assistant"
                history_tuples.append((role, msg.content))
        
        reply = answer_conversational_query(req.query, history_tuples)
        return {"reply": reply}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/api/export-report")
def api_export_report():
    try:
        report_md = generate_weekly_summary()
        return {"report_markdown": report_md}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
