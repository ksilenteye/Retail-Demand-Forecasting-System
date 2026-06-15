import { useState, useEffect, useRef } from 'react';
import { 
  TrendingUp, 
  AlertTriangle, 
  DollarSign, 
  Package, 
  Calendar, 
  MessageSquare, 
  FileText, 
  RefreshCw, 
  Send, 
  Download, 
  Tag, 
  Activity,
  ArrowRight
} from 'lucide-react';
import {
  ResponsiveContainer,
  ComposedChart,
  Line,
  Bar,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  Legend,
  Area,
  BarChart
} from 'recharts';

// API base URL helper
const API_BASE = '/api';

interface Product {
  id: number;
  name: string;
  category: string;
  price: number;
  cost: number;
  min_stock_level: number;
}

interface DashboardMetrics {
  revenue: number;
  revenueGrowth: number;
  unitsSold: number;
  lowStockCount: number;
  activePromotions: number;
  topCategory: string;
}

interface ReorderItem {
  product_id: number;
  name: string;
  category: string;
  current_stock: number;
  min_stock_level: number;
  forecasted_demand_28d: number;
  reorder_quantity: number;
  is_low_stock: boolean;
  needs_reorder: boolean;
  ai_explanation: string;
}

interface ChatMessage {
  role: 'manager' | 'assistant';
  content: string;
}

export default function App() {
  const [activeTab, setActiveTab] = useState<string>('dashboard');
  const [products, setProducts] = useState<Product[]>([]);
  const [selectedProductId, setSelectedProductId] = useState<number>(1);
  const [metrics, setMetrics] = useState<DashboardMetrics | null>(null);
  const [reorders, setReorders] = useState<ReorderItem[]>([]);
  
  // Forecasting states
  const [historicalSales, setHistoricalSales] = useState<any[]>([]);
  const [forecastData, setForecastData] = useState<any[]>([]);
  const [forecastMetrics, setForecastMetrics] = useState<any | null>(null);
  const [baselineMetrics, setBaselineMetrics] = useState<any | null>(null);
  
  // What-if scenario parameters
  const [priceMultiplier, setPriceMultiplier] = useState<number>(1.0);
  const [promoDiscount, setPromoDiscount] = useState<number>(0.0);
  const [isRefreshingForecast, setIsRefreshingForecast] = useState<boolean>(false);
  
  // Seasonality states
  const [seasonalData, setSeasonalData] = useState<any | null>(null);
  
  // Chatbot states
  const [chatHistory, setChatHistory] = useState<ChatMessage[]>([]);
  const [chatQuery, setChatQuery] = useState<string>('');
  const [isTyping, setIsTyping] = useState<boolean>(false);
  const chatEndRef = useRef<HTMLDivElement>(null);
  
  // Report states
  const [reportMarkdown, setReportMarkdown] = useState<string>('');
  const [isLoadingReport, setIsLoadingReport] = useState<boolean>(false);

  // General loader/error states
  const [isLoading, setIsLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);

  // Initialize: Load products, dashboard metrics, and reorder alerts
  useEffect(() => {
    async function loadInitialData() {
      try {
        setIsLoading(true);
        setError(null);
        
        const [prodRes, metRes, reoRes] = await Promise.all([
          fetch(`${API_BASE}/products`),
          fetch(`${API_BASE}/dashboard-metrics`),
          fetch(`${API_BASE}/reorder-recommendations`)
        ]);

        if (!prodRes.ok || !metRes.ok || !reoRes.ok) {
          throw new Error("Failed to load initial workspace data.");
        }

        const prods = await prodRes.json();
        const mets = await metRes.json();
        const reos = await reoRes.json();

        setProducts(prods);
        setMetrics(mets);
        setReorders(reos);
        
        if (prods.length > 0) {
          setSelectedProductId(prods[0].id);
        }
      } catch (err: any) {
        setError(err.message || "An error occurred during initial loading.");
      } finally {
        setIsLoading(false);
      }
    }
    loadInitialData();
    
    // Set greeting chat
    setChatHistory([
      { role: 'assistant', content: "Hello! I am your **AI Retail Inventory & Forecasting Assistant**. I can analyze demand, explain sales changes, recommend restocking orders, or draft business summaries. How can I assist you today?" }
    ]);
  }, []);

  // Fetch product-specific details (forecast, seasonality, history) when product or sliders change
  useEffect(() => {
    if (!selectedProductId) return;

    async function loadProductData() {
      try {
        setIsRefreshingForecast(true);
        // Load history and seasonality once
        const [histRes, seasRes] = await Promise.all([
          fetch(`${API_BASE}/historical/${selectedProductId}`),
          fetch(`${API_BASE}/seasonality/${selectedProductId}`)
        ]);

        if (!histRes.ok || !seasRes.ok) {
          throw new Error("Failed to fetch product profiles.");
        }

        const hist = await histRes.ok ? await histRes.json() : [];
        const seas = await seasRes.ok ? await seasRes.json() : null;

        setHistoricalSales(hist);
        setSeasonalData(seas);
        
        // Fetch forecast with what-if settings
        await fetchForecast(selectedProductId, priceMultiplier, promoDiscount);
      } catch (err: any) {
        console.error("Error loading product detail data:", err);
      } finally {
        setIsRefreshingForecast(false);
      }
    }

    loadProductData();
  }, [selectedProductId]);

  // Handle What-If updates
  const handleWhatIfApply = async () => {
    setIsRefreshingForecast(true);
    try {
      await fetchForecast(selectedProductId, priceMultiplier, promoDiscount);
    } catch (e) {
      console.error(e);
    } finally {
      setIsRefreshingForecast(false);
    }
  };

  const fetchForecast = async (prodId: number, multiplier: number, discount: number) => {
    const res = await fetch(`${API_BASE}/forecast/${prodId}?price_multiplier=${multiplier}&promo_discount=${discount}`);
    if (!res.ok) throw new Error("Forecast failed.");
    const data = await res.json();
    setForecastData(data.predictions);
    setForecastMetrics(data.metrics);
    setBaselineMetrics(data.baseline);
  };

  // Scroll chat to bottom
  useEffect(() => {
    chatEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [chatHistory, isTyping]);

  // Chat queries handler
  const handleChatSend = async (queryText?: string) => {
    const query = queryText || chatQuery;
    if (!query.trim()) return;

    const updatedHistory: ChatMessage[] = [...chatHistory, { role: 'manager', content: query }];
    setChatHistory(updatedHistory);
    setChatQuery('');
    setIsTyping(true);

    try {
      const res = await fetch(`${API_BASE}/chat`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          query: query,
          chat_history: updatedHistory.slice(0, -1) // Excluding the latest message
        })
      });

      if (!res.ok) throw new Error("Assistant error.");
      const data = await res.json();
      setChatHistory(prev => [...prev, { role: 'assistant', content: data.reply }]);
    } catch (err) {
      setChatHistory(prev => [...prev, { role: 'assistant', content: "Sorry, I had trouble analyzing that request. Please try again." }]);
    } finally {
      setIsTyping(false);
    }
  };

  // Fetch Markdown Report
  const loadReport = async () => {
    try {
      setIsLoadingReport(true);
      const res = await fetch(`${API_BASE}/export-report`);
      if (!res.ok) throw new Error("Report fetch failed.");
      const data = await res.json();
      setReportMarkdown(data.report_markdown);
    } catch (err) {
      setReportMarkdown("### Failed to generate report.\nPlease verify the backend is running.");
    } finally {
      setIsLoadingReport(false);
    }
  };

  useEffect(() => {
    if (activeTab === 'reports' && !reportMarkdown) {
      loadReport();
    }
  }, [activeTab]);

  // Helper: Format Markdown snippets for UI rendering
  const renderMarkdown = (md: string) => {
    return md.split('\n').map((line, idx) => {
      let content = line;
      
      // Headers
      if (line.startsWith('### ')) {
        return <h4 key={idx} style={{ margin: '14px 0 8px', color: '#fff', fontSize: '1rem' }}>{line.replace('### ', '')}</h4>;
      }
      if (line.startsWith('## ')) {
        return <h3 key={idx} style={{ margin: '20px 0 10px', color: '#fff', fontSize: '1.2rem' }}>{line.replace('## ', '')}</h3>;
      }
      if (line.startsWith('# ')) {
        return <h2 key={idx} style={{ margin: '0 0 16px', color: '#38bdf8', fontSize: '1.4rem' }}>{line.replace('# ', '')}</h2>;
      }
      
      // Bullets
      if (line.startsWith('- ') || line.startsWith('* ')) {
        const bulletText = line.replace(/^[-*]\s+/, '');
        return (
          <li key={idx} style={{ marginLeft: '16px', marginBottom: '4px', fontSize: '0.875rem', color: '#e2e8f0' }}>
            {parseBoldText(bulletText)}
          </li>
        );
      }

      // Numbers
      if (/^\d+\.\s+/.test(line)) {
        const numText = line.replace(/^\d+\.\s+/, '');
        const num = line.match(/^\d+/)![0];
        return (
          <div key={idx} style={{ display: 'flex', gap: '8px', marginBottom: '6px', fontSize: '0.875rem', color: '#e2e8f0' }}>
            <strong>{num}.</strong>
            <span>{parseBoldText(numText)}</span>
          </div>
        );
      }
      
      return <p key={idx} style={{ marginBottom: '10px', fontSize: '0.875rem', lineHeight: '1.5', color: '#cbd5e1' }}>{parseBoldText(content)}</p>;
    });
  };

  const parseBoldText = (text: string) => {
    const parts = text.split(/\*\*(.*?)\*\*/g);
    return parts.map((part, i) => i % 2 === 1 ? <strong key={i}>{part}</strong> : part);
  };

  // Prepare data for Recharts (combining 60 days of history and 28 days of forecast)
  const getCombinedChartData = () => {
    if (historicalSales.length === 0) return [];
    
    // Tail historical sales to last 45 days for better visibility
    const historyTail = historicalSales.slice(-45).map(h => ({
      date: h.date,
      actual: h.quantity,
      forecast: null,
      price: h.price,
      isPromo: h.promotion_id !== null
    }));
    
    const futureForecast = forecastData.map(f => ({
      date: f.date,
      actual: null,
      forecast: f.demand,
      price: f.price,
      isPromo: f.is_promotion
    }));
    
    return [...historyTail, ...futureForecast];
  };

  const combinedChartData = getCombinedChartData();
  const currentProduct = products.find(p => p.id === selectedProductId);

  // Restock calculation
  const totaldeficit = reorders.reduce((sum, item) => sum + (item.is_low_stock ? 1 : 0), 0);

  return (
    <div className="app-container">
      {/* Sidebar Navigation */}
      <aside className="sidebar">
        <div className="logo-container">
          <Activity className="logo-icon" />
          <span className="logo-text">Retail Forecast AI</span>
        </div>
        
        <nav>
          <ul className="nav-menu">
            <li>
              <a 
                className={`nav-item ${activeTab === 'dashboard' ? 'active' : ''}`}
                onClick={() => setActiveTab('dashboard')}
              >
                <TrendingUp />
                Dashboard Metrics
              </a>
            </li>
            <li>
              <a 
                className={`nav-item ${activeTab === 'forecasting' ? 'active' : ''}`}
                onClick={() => setActiveTab('forecasting')}
              >
                <Activity />
                Demand Forecasting
              </a>
            </li>
            <li>
              <a 
                className={`nav-item ${activeTab === 'reordering' ? 'active' : ''}`}
                onClick={() => setActiveTab('reordering')}
              >
                <Package />
                Inventory & Restocking
              </a>
            </li>
            <li>
              <a 
                className={`nav-item ${activeTab === 'seasonality' ? 'active' : ''}`}
                onClick={() => setActiveTab('seasonality')}
              >
                <Calendar />
                Seasonality Analysis
              </a>
            </li>
            <li>
              <a 
                className={`nav-item ${activeTab === 'chatbot' ? 'active' : ''}`}
                onClick={() => setActiveTab('chatbot')}
              >
                <MessageSquare />
                Conversational AI
              </a>
            </li>
            <li>
              <a 
                className={`nav-item ${activeTab === 'reports' ? 'active' : ''}`}
                onClick={() => setActiveTab('reports')}
              >
                <FileText />
                Executive Reports
              </a>
            </li>
          </ul>
        </nav>
        
        <div className="sidebar-footer">
          <div>System: Ready</div>
          <div>Mode: {API_BASE ? "Connected Backend" : "Stand-alone"}</div>
          <div>Date: 2026-06-15</div>
        </div>
      </aside>

      {/* Main Content Area */}
      <main className="main-content">
        <header className="top-bar">
          <h1 className="top-bar-title">
            {activeTab === 'dashboard' && 'Dashboard Performance Overview'}
            {activeTab === 'forecasting' && 'AI Demand Forecasting Engine'}
            {activeTab === 'reordering' && 'Optimal Restocking Recommendations'}
            {activeTab === 'seasonality' && 'Seasonal Trend & Marketing Analysis'}
            {activeTab === 'chatbot' && 'Interactive Business Intelligence Assistant'}
            {activeTab === 'reports' && 'AI-Generated Executive Performance Reports'}
          </h1>
          
          <div className="top-bar-meta">
            {totaldeficit > 0 && (
              <div className="meta-pill alert">
                <AlertTriangle size={14} />
                <span>{totaldeficit} Low Stock Alerts</span>
              </div>
            )}
            <div className="meta-pill">
              <Calendar size={14} />
              <span>June 15, 2026</span>
            </div>
          </div>
        </header>

        <div className="content-body">
          {error && <div className="error-banner"><AlertTriangle /> {error}</div>}
          
          {isLoading ? (
            <div className="loading-spinner-container">
              <div className="loading-spinner"></div>
              <span>Initializing forecasting databases and loading metrics...</span>
            </div>
          ) : (
            <>
              {/* TAB 1: DASHBOARD OVERVIEW */}
              {activeTab === 'dashboard' && (
                <div style={{ display: 'flex', flexDirection: 'column', gap: '24px' }}>
                  {/* KPI Row */}
                  {metrics && (
                    <div className="kpi-grid">
                      <div className="glass-card kpi-card">
                        <div className="kpi-info">
                          <span className="kpi-label">30d Revenue</span>
                          <span className="kpi-value">${metrics.revenue.toLocaleString()}</span>
                          <span className={`kpi-growth ${metrics.revenueGrowth >= 0 ? 'up' : 'down'}`}>
                            {metrics.revenueGrowth >= 0 ? '+' : ''}{metrics.revenueGrowth}% vs last month
                          </span>
                        </div>
                        <div className="kpi-icon-container">
                          <DollarSign />
                        </div>
                      </div>
                      
                      <div className="glass-card kpi-card">
                        <div className="kpi-info">
                          <span className="kpi-label">Units Sold</span>
                          <span className="kpi-value">{metrics.unitsSold.toLocaleString()}</span>
                          <span className="kpi-growth up" style={{ color: '#cbd5e1' }}>Across all categories</span>
                        </div>
                        <div className="kpi-icon-container">
                          <TrendingUp />
                        </div>
                      </div>

                      <div className="glass-card kpi-card">
                        <div className="kpi-info">
                          <span className="kpi-label">Low Stock Alerts</span>
                          <span className="kpi-value" style={{ color: metrics.lowStockCount > 0 ? '#f43f5e' : '#fff' }}>
                            {metrics.lowStockCount}
                          </span>
                          <span className="kpi-growth down">Action required immediately</span>
                        </div>
                        <div className="kpi-icon-container">
                          <AlertTriangle />
                        </div>
                      </div>

                      <div className="glass-card kpi-card">
                        <div className="kpi-info">
                          <span className="kpi-label">Top Category</span>
                          <span className="kpi-value" style={{ fontSize: '1.35rem', paddingTop: '8px' }}>
                            {metrics.topCategory}
                          </span>
                          <span className="kpi-growth up">Leading item sales</span>
                        </div>
                        <div className="kpi-icon-container">
                          <Package />
                        </div>
                      </div>
                    </div>
                  )}

                  {/* Main Grid */}
                  <div className="dashboard-layout">
                    {/* Left Panel: Historical Chart & Selection */}
                    <div className="left-section">
                      <div className="glass-card">
                        <div className="section-header">
                          <h3 className="section-title"><TrendingUp /> Historical Demand & 28-day Forecast</h3>
                          <select 
                            className="custom-select"
                            value={selectedProductId}
                            onChange={(e) => setSelectedProductId(Number(e.target.value))}
                          >
                            {products.map(p => (
                              <option key={p.id} value={p.id}>{p.name} ({p.category})</option>
                            ))}
                          </select>
                        </div>
                        
                        {isRefreshingForecast ? (
                          <div className="loading-spinner-container" style={{ height: '320px' }}>
                            <div className="loading-spinner"></div>
                            <span>Recalculating machine learning forecast window...</span>
                          </div>
                        ) : (
                          <div className="chart-container">
                            <ResponsiveContainer width="100%" height="100%">
                              <ComposedChart data={combinedChartData}>
                                <CartesianGrid strokeDasharray="3 3" stroke="rgba(255,255,255,0.05)" />
                                <XAxis dataKey="date" stroke="#64748b" tick={{ fontSize: 10 }} />
                                <YAxis stroke="#64748b" label={{ value: 'Quantity', angle: -90, position: 'insideLeft', fill: '#64748b' }} />
                                <Tooltip 
                                  contentStyle={{ backgroundColor: '#0f172a', border: '1px solid rgba(255,255,255,0.1)', color: '#fff', borderRadius: '8px' }}
                                />
                                <Legend />
                                <Area type="monotone" dataKey="actual" name="Historical Sales" fill="url(#colorActual)" stroke="#38bdf8" strokeWidth={2} />
                                <Line type="monotone" dataKey="forecast" name="Forecast (Next 28d)" stroke="#6366f1" strokeWidth={2.5} strokeDasharray="5 5" dot={{ r: 2 }} />
                                <defs>
                                  <linearGradient id="colorActual" x1="0" y1="0" x2="0" y2="1">
                                    <stop offset="5%" stopColor="#38bdf8" stopOpacity={0.2}/>
                                    <stop offset="95%" stopColor="#38bdf8" stopOpacity={0}/>
                                  </linearGradient>
                                </defs>
                              </ComposedChart>
                            </ResponsiveContainer>
                          </div>
                        )}
                      </div>

                      {/* Stock Status Table */}
                      <div className="glass-card">
                        <div className="section-header">
                          <h3 className="section-title"><Package /> Stock Level Alerts & Safety Inventory</h3>
                        </div>
                        <div className="table-container">
                          <table className="custom-table">
                            <thead>
                              <tr>
                                <th>Product Name</th>
                                <th>Category</th>
                                <th>Unit Price</th>
                                <th>Current Stock</th>
                                <th>Safety Limit</th>
                                <th>Status</th>
                              </tr>
                            </thead>
                            <tbody>
                              {reorders.map(item => (
                                <tr key={item.product_id} style={{ cursor: 'pointer' }} onClick={() => { setSelectedProductId(item.product_id); setActiveTab('forecasting'); }}>
                                  <td style={{ fontWeight: '500' }}>{item.name}</td>
                                  <td>{item.category}</td>
                                  <td>${products.find(p => p.id === item.product_id)?.price.toFixed(2)}</td>
                                  <td style={{ color: item.is_low_stock ? '#f43f5e' : '#f8fafc', fontWeight: item.is_low_stock ? '700' : '400' }}>
                                    {item.current_stock}
                                  </td>
                                  <td>{item.min_stock_level}</td>
                                  <td>
                                    {item.is_low_stock ? (
                                      <span className="badge danger">Low Stock</span>
                                    ) : (
                                      <span className="badge success">Healthy</span>
                                    )}
                                  </td>
                                </tr>
                              ))}
                            </tbody>
                          </table>
                        </div>
                      </div>
                    </div>

                    {/* Right Panel: AI Assistant Insight Brief */}
                    <div className="right-section">
                      <div className="glass-card" style={{ flexGrow: 1, display: 'flex', flexDirection: 'column' }}>
                        <div className="section-header">
                          <h3 className="section-title"><MessageSquare /> AI Executive Insights</h3>
                        </div>
                        
                        <div style={{ flexGrow: 1, display: 'flex', flexDirection: 'column', gap: '16px', fontSize: '0.85rem' }}>
                          <div style={{ padding: '16px', borderRadius: '10px', backgroundColor: 'rgba(56, 189, 248, 0.03)', border: '1px solid rgba(56, 189, 248, 0.1)' }}>
                            <strong style={{ color: '#fff', display: 'block', marginBottom: '8px' }}>Store Overview (Automated):</strong>
                            <p style={{ color: '#94a3b8', lineHeight: '1.45' }}>
                              We currently have {totaldeficit} active low-stock exceptions requiring restocking workflows. Demand for beverages and sweets is climbing rapidly due to summer season adjustments, while electronics remains flat but highly responsive to promotions.
                            </p>
                          </div>
                          
                          <div style={{ padding: '16px', borderRadius: '10px', backgroundColor: 'rgba(99, 102, 241, 0.03)', border: '1px solid rgba(99, 102, 241, 0.1)' }}>
                            <strong style={{ color: '#fff', display: 'block', marginBottom: '8px' }}>Model Training Quality:</strong>
                            <div style={{ display: 'flex', flexDirection: 'column', gap: '4px', color: '#94a3b8' }}>
                              <div>Algorithm: RandomForestRegressor</div>
                              <div>Splits: 2.5 yrs train / 28-day chronological validation</div>
                              {forecastMetrics && (
                                <>
                                  <div>Current Validation WAPE: <strong>{forecastMetrics.wape}%</strong></div>
                                  <div>Naive Baseline WAPE: <strong>{baselineMetrics?.wape}%</strong></div>
                                </>
                              )}
                            </div>
                          </div>

                          <div style={{ marginTop: 'auto', display: 'flex', flexDirection: 'column', gap: '8px' }}>
                            <button 
                              className="action-btn"
                              style={{ width: '100%', justifyContent: 'center' }}
                              onClick={() => setActiveTab('chatbot')}
                            >
                              Open Conversational Chat <ArrowRight size={14} />
                            </button>
                            <button 
                              className="action-btn secondary"
                              style={{ width: '100%', justifyContent: 'center' }}
                              onClick={() => setActiveTab('reports')}
                            >
                              View Executive PDF Summary
                            </button>
                          </div>
                        </div>
                      </div>
                    </div>
                  </div>
                </div>
              )}

              {/* TAB 2: DEMAND FORECASTING WITH WHAT-IF SCENARIOS */}
              {activeTab === 'forecasting' && (
                <div style={{ display: 'flex', flexDirection: 'column', gap: '24px' }}>
                  {/* Select product row */}
                  <div className="glass-card" style={{ padding: '20px 24px' }}>
                    <div className="controls-row" style={{ marginBottom: 0 }}>
                      <div style={{ display: 'flex', flexDirection: 'column', gap: '6px' }}>
                        <span style={{ fontSize: '0.8rem', color: 'var(--text-muted)' }}>Select Active Product</span>
                        <select 
                          className="custom-select"
                          value={selectedProductId}
                          onChange={(e) => setSelectedProductId(Number(e.target.value))}
                        >
                          {products.map(p => (
                            <option key={p.id} value={p.id}>{p.name}</option>
                          ))}
                        </select>
                      </div>
                      
                      {currentProduct && (
                        <div style={{ display: 'flex', gap: '24px', marginLeft: '24px' }}>
                          <div>
                            <span style={{ fontSize: '0.75rem', color: '#64748b', display: 'block' }}>Base price</span>
                            <strong style={{ color: '#fff', fontSize: '1.05rem' }}>${currentProduct.price.toFixed(2)}</strong>
                          </div>
                          <div>
                            <span style={{ fontSize: '0.75rem', color: '#64748b', display: 'block' }}>Min safety stock</span>
                            <strong style={{ color: '#fff', fontSize: '1.05rem' }}>{currentProduct.min_stock_level} units</strong>
                          </div>
                          <div>
                            <span style={{ fontSize: '0.75rem', color: '#64748b', display: 'block' }}>Category</span>
                            <span className="badge success" style={{ textTransform: 'none', padding: '2px 8px', marginTop: '4px' }}>{currentProduct.category}</span>
                          </div>
                        </div>
                      )}
                    </div>
                  </div>

                  {/* Main Grid: Graph + Sliders */}
                  <div style={{ display: 'grid', gridTemplateColumns: '3fr 1.25fr', gap: '24px' }}>
                    {/* Graph Panel */}
                    <div className="glass-card">
                      <div className="section-header">
                        <h3 className="section-title"><TrendingUp /> Dynamic demand forecast curves</h3>
                        {forecastMetrics && (
                          <div style={{ fontSize: '0.8rem', color: 'var(--text-muted)' }}>
                            Model Quality WAPE: <strong style={{ color: '#10b981' }}>{forecastMetrics.wape}%</strong> (vs. Naive Baseline: {baselineMetrics?.wape}%)
                          </div>
                        )}
                      </div>
                      
                      {isRefreshingForecast ? (
                        <div className="loading-spinner-container" style={{ height: '320px' }}>
                          <div className="loading-spinner"></div>
                          <span>Recalculating forecast based on new pricing & promotional inputs...</span>
                        </div>
                      ) : (
                        <div className="chart-container">
                          <ResponsiveContainer width="100%" height="100%">
                            <ComposedChart data={combinedChartData}>
                              <CartesianGrid strokeDasharray="3 3" stroke="rgba(255,255,255,0.05)" />
                              <XAxis dataKey="date" stroke="#64748b" tick={{ fontSize: 10 }} />
                              <YAxis stroke="#64748b" />
                              <Tooltip 
                                contentStyle={{ backgroundColor: '#0f172a', border: '1px solid rgba(255,255,255,0.1)', color: '#fff', borderRadius: '8px' }}
                              />
                              <Legend />
                              <Area type="monotone" dataKey="actual" name="Historical Sales" fill="url(#colorForecastActual)" stroke="#38bdf8" strokeWidth={2} />
                              <Line type="monotone" dataKey="forecast" name="Projected Demand (Sliders Applied)" stroke="#818cf8" strokeWidth={2.5} dot={{ r: 2 }} />
                              <defs>
                                <linearGradient id="colorForecastActual" x1="0" y1="0" x2="0" y2="1">
                                  <stop offset="5%" stopColor="#38bdf8" stopOpacity={0.15}/>
                                  <stop offset="95%" stopColor="#38bdf8" stopOpacity={0}/>
                                </linearGradient>
                              </defs>
                            </ComposedChart>
                          </ResponsiveContainer>
                        </div>
                      )}
                    </div>

                    {/* What-If Control Panel */}
                    <div className="glass-card" style={{ display: 'flex', flexDirection: 'column' }}>
                      <div className="section-header">
                        <h3 className="section-title"><Tag /> What-If Scenario Builder</h3>
                      </div>
                      
                      <div className="whatif-panel" style={{ flexGrow: 1 }}>
                        <div className="whatif-slider-group">
                          <div className="slider-label-row">
                            <span className="slider-name">Retail Price Adjustment</span>
                            <span className="slider-value">
                              {priceMultiplier === 1.0 ? 'Normal price' : `${Math.round((priceMultiplier - 1.0) * 100)}%`} (${(currentProduct ? currentProduct.price * priceMultiplier : 0).toFixed(2)})
                            </span>
                          </div>
                          <input 
                            type="range" 
                            className="custom-slider"
                            min="0.5" 
                            max="2.0" 
                            step="0.05"
                            value={priceMultiplier} 
                            onChange={(e) => setPriceMultiplier(Number(e.target.value))}
                          />
                        </div>

                        <div className="whatif-slider-group">
                          <div className="slider-label-row">
                            <span className="slider-name">Promotional Discount</span>
                            <span className="slider-value">{Math.round(promoDiscount * 100)}% Off</span>
                          </div>
                          <input 
                            type="range" 
                            className="custom-slider"
                            min="0.0" 
                            max="0.80" 
                            step="0.05"
                            value={promoDiscount} 
                            onChange={(e) => setPromoDiscount(Number(e.target.value))}
                          />
                        </div>

                        <button 
                          className="action-btn"
                          style={{ width: '100%', justifyContent: 'center', marginTop: '8px' }}
                          onClick={handleWhatIfApply}
                          disabled={isRefreshingForecast}
                        >
                          <RefreshCw className={isRefreshingForecast ? 'spin' : ''} size={14} style={{ marginRight: '6px' }} />
                          Apply Parameters & Predict
                        </button>
                        
                        <div className="whatif-alert" style={{ marginTop: 'auto' }}>
                          <strong>Price Elasticity:</strong> Category elasticities are estimated dynamically (Beverages: -1.2, Groceries: -0.8, Electronics: -2.2). Decreasing prices or increasing promotions will simulate demand curve shifts based on historical promotions and price multipliers.
                        </div>
                      </div>
                    </div>
                  </div>

                  {/* Restocking summary card */}
                  {currentProduct && reorders.find(r => r.product_id === selectedProductId) && (
                    <div className="glass-card" style={{ display: 'flex', flexDirection: 'column', gap: '10px' }}>
                      <div className="section-header" style={{ marginBottom: '6px' }}>
                        <h4 style={{ color: '#fff', fontSize: '0.95rem' }}>AI Forecast Interpretation for {currentProduct.name}</h4>
                      </div>
                      <div className="reorder-ai-advise">
                        {reorders.find(r => r.product_id === selectedProductId)?.ai_explanation}
                      </div>
                    </div>
                  )}
                </div>
              )}

              {/* TAB 3: RESTOCKING & INVENTORY */}
              {activeTab === 'reordering' && (
                <div style={{ display: 'flex', flexDirection: 'column', gap: '24px' }}>
                  <div className="glass-card" style={{ padding: '16px 24px', display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                    <div>
                      <h3 style={{ color: '#fff', fontSize: '1.1rem', marginBottom: '4px' }}>Automated Purchase Order Recommendations</h3>
                      <span style={{ fontSize: '0.8rem', color: 'var(--text-muted)' }}>Required order quantities to cover next 28 days of forecasted demand plus safety margins.</span>
                    </div>
                    <div style={{ display: 'flex', gap: '16px' }}>
                      <div className="meta-pill" style={{ color: '#10b981', borderColor: 'rgba(16, 185, 129, 0.2)', backgroundColor: 'rgba(16,185,129,0.03)' }}>
                        <strong>{reorders.filter(r => r.needs_reorder).length} Items Need Restocking</strong>
                      </div>
                    </div>
                  </div>

                  <div className="reorder-layout">
                    {/* List of reorder suggestions */}
                    <div className="reorder-list-container">
                      {reorders.map(item => (
                        <div key={item.product_id} className={`reorder-card ${item.is_low_stock ? 'critical' : ''}`}>
                          <div className="reorder-card-header">
                            <div>
                              <span className="product-name-txt">{item.name}</span>
                              <span style={{ marginLeft: '12px' }} className="category-tag">{item.category}</span>
                            </div>
                            <div>
                              {item.is_low_stock ? (
                                <span className="badge danger">Critical Shortage</span>
                              ) : item.needs_reorder ? (
                                <span className="badge warning">Reorder Suggested</span>
                              ) : (
                                <span className="badge success">Stock Level OK</span>
                              )}
                            </div>
                          </div>

                          <div className="reorder-stats-grid">
                            <div className="reorder-stat-item">
                              <span className="stat-item-label">Current Stock</span>
                              <span className={`stat-item-value ${item.is_low_stock ? 'alert-qty' : ''}`}>{item.current_stock}</span>
                            </div>
                            <div className="reorder-stat-item">
                              <span className="stat-item-label">Min Safety Limit</span>
                              <span className="stat-item-value">{item.min_stock_level}</span>
                            </div>
                            <div className="reorder-stat-item">
                              <span className="stat-item-label">Projected Sales (28d)</span>
                              <span className="stat-item-value highlight">{item.forecasted_demand_28d}</span>
                            </div>
                            <div className="reorder-stat-item">
                              <span className="stat-item-label">Suggested Order</span>
                              <span className="stat-item-value" style={{ color: item.reorder_quantity > 0 ? '#818cf8' : '#fff', fontWeight: '700' }}>
                                {item.reorder_quantity} units
                              </span>
                            </div>
                          </div>

                          <div className="reorder-ai-advise">
                            <strong>AI Planner:</strong> {item.ai_explanation}
                          </div>
                        </div>
                      ))}
                    </div>

                    {/* Quick Action Pane */}
                    <div style={{ display: 'flex', flexDirection: 'column', gap: '24px' }}>
                      <div className="glass-card">
                        <h3 className="section-title" style={{ marginBottom: '14px' }}><Package /> Restocking Summary</h3>
                        <div style={{ display: 'flex', flexDirection: 'column', gap: '12px', fontSize: '0.85rem' }}>
                          <div style={{ display: 'flex', justifyContent: 'space-between', borderBottom: '1px solid var(--border-subtle)', paddingBottom: '8px' }}>
                            <span style={{ color: 'var(--text-muted)' }}>Items under minimum:</span>
                            <span style={{ fontWeight: '600', color: '#fff' }}>{reorders.filter(r => r.is_low_stock).length} products</span>
                          </div>
                          <div style={{ display: 'flex', justifyContent: 'space-between', borderBottom: '1px solid var(--border-subtle)', paddingBottom: '8px' }}>
                            <span style={{ color: 'var(--text-muted)' }}>Total items to reorder:</span>
                            <span style={{ fontWeight: '600', color: '#fff' }}>{reorders.filter(r => r.needs_reorder).length} products</span>
                          </div>
                          <div style={{ display: 'flex', justifyContent: 'space-between', borderBottom: '1px solid var(--border-subtle)', paddingBottom: '8px' }}>
                            <span style={{ color: 'var(--text-muted)' }}>Total restock units:</span>
                            <span style={{ fontWeight: '600', color: '#38bdf8', fontSize: '1rem' }}>
                              {reorders.reduce((sum, r) => sum + r.reorder_quantity, 0).toLocaleString()} units
                            </span>
                          </div>
                          
                          <button 
                            className="action-btn"
                            style={{ width: '100%', justifyContent: 'center', marginTop: '16px' }}
                            onClick={() => {
                              alert("Drafted Purchase Orders! Reorder recommendations exported to ERP queue.");
                            }}
                          >
                            Generate ERP Purchase Orders
                          </button>
                        </div>
                      </div>
                    </div>
                  </div>
                </div>
              )}

              {/* TAB 4: SEASONALITY ANALYSIS */}
              {activeTab === 'seasonality' && (
                <div style={{ display: 'flex', flexDirection: 'column', gap: '24px' }}>
                  {/* Selector card */}
                  <div className="glass-card" style={{ padding: '20px 24px' }}>
                    <div className="controls-row" style={{ marginBottom: 0 }}>
                      <div style={{ display: 'flex', flexDirection: 'column', gap: '6px' }}>
                        <span style={{ fontSize: '0.8rem', color: 'var(--text-muted)' }}>Select Product to Analyze Seasonality</span>
                        <select 
                          className="custom-select"
                          value={selectedProductId}
                          onChange={(e) => setSelectedProductId(Number(e.target.value))}
                        >
                          {products.map(p => (
                            <option key={p.id} value={p.id}>{p.name}</option>
                          ))}
                        </select>
                      </div>
                    </div>
                  </div>

                  {seasonalData ? (
                    <>
                      {/* Graphs Grid */}
                      <div className="seasonality-grid">
                        {/* Day of Week */}
                        <div className="glass-card">
                          <h3 className="section-title" style={{ marginBottom: '14px' }}><Calendar /> Weekly Demand Profile (Day of Week Average)</h3>
                          <div className="chart-container" style={{ height: '260px' }}>
                            <ResponsiveContainer width="100%" height="100%">
                              <BarChart data={seasonalData.day_of_week_profile}>
                                <CartesianGrid strokeDasharray="3 3" stroke="rgba(255,255,255,0.05)" />
                                <XAxis dataKey="day" stroke="#64748b" tick={{ fontSize: 10 }} />
                                <YAxis stroke="#64748b" />
                                <Tooltip 
                                  contentStyle={{ backgroundColor: '#0f172a', border: '1px solid rgba(255,255,255,0.1)', color: '#fff', borderRadius: '8px' }}
                                />
                                <Bar dataKey="avg_sales" name="Average Units Sold" fill="#38bdf8" radius={[4, 4, 0, 0]} />
                              </BarChart>
                            </ResponsiveContainer>
                          </div>
                        </div>

                        {/* Monthly Index */}
                        <div className="glass-card">
                          <h3 className="section-title" style={{ marginBottom: '14px' }}><Calendar /> Yearly Seasonality Profile (Monthly Index)</h3>
                          <div className="chart-container" style={{ height: '260px' }}>
                            <ResponsiveContainer width="100%" height="100%">
                              <ComposedChart data={seasonalData.monthly_profile}>
                                <CartesianGrid strokeDasharray="3 3" stroke="rgba(255,255,255,0.05)" />
                                <XAxis dataKey="month" stroke="#64748b" tick={{ fontSize: 10 }} />
                                <YAxis stroke="#64748b" />
                                <Tooltip 
                                  contentStyle={{ backgroundColor: '#0f172a', border: '1px solid rgba(255,255,255,0.1)', color: '#fff', borderRadius: '8px' }}
                                />
                                <Legend />
                                <Bar dataKey="avg_sales" name="Average Monthly Sales" fill="#6366f1" radius={[4, 4, 0, 0]} />
                                <Line type="monotone" dataKey="seasonal_index" name="Seasonal Index Ratio" stroke="#10b981" strokeWidth={2} yAxisId={0} dot={{ r: 3 }} />
                              </ComposedChart>
                            </ResponsiveContainer>
                          </div>
                        </div>
                      </div>

                      {/* Lifts Section */}
                      <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '24px' }}>
                        {/* Holiday Lifts */}
                        <div className="glass-card">
                          <h3 className="section-title"><TrendingUp /> Event & Holiday Demand Boosts</h3>
                          <div className="lifts-list">
                            {seasonalData.holiday_lifts.map((h: any) => (
                              <div key={h.holiday} className="lift-item">
                                <span className="lift-label">{h.holiday} Holiday Period</span>
                                <span className={`lift-value ${h.lift_multiplier > 1.1 ? 'up' : ''}`}>
                                  {h.lift_multiplier > 1.0 ? `+${Math.round((h.lift_multiplier - 1.0) * 100)}%` : 'No lift'} ({h.lift_multiplier.toFixed(1)}x)
                                </span>
                              </div>
                            ))}
                          </div>
                        </div>

                        {/* Promotional lifts */}
                        <div className="glass-card" style={{ display: 'flex', flexDirection: 'column' }}>
                          <h3 className="section-title"><Tag /> Marketing Promotion Performance Lift</h3>
                          <div style={{ flexGrow: 1, display: 'flex', flexDirection: 'column', justifyContent: 'center', gap: '20px', padding: '10px 0' }}>
                            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', borderBottom: '1px solid var(--border-subtle)', paddingBottom: '12px' }}>
                              <span style={{ fontSize: '0.9rem', color: 'var(--text-muted)' }}>Average Sales during Promotion:</span>
                              <strong style={{ fontSize: '1.25rem', color: '#fff' }}>{seasonalData.promo_lift.avg_sales_promo.toFixed(1)} units/day</strong>
                            </div>
                            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', borderBottom: '1px solid var(--border-subtle)', paddingBottom: '12px' }}>
                              <span style={{ fontSize: '0.9rem', color: 'var(--text-muted)' }}>Average Sales during Normal Days:</span>
                              <strong style={{ fontSize: '1.25rem', color: '#fff' }}>{seasonalData.promo_lift.avg_sales_normal.toFixed(1)} units/day</strong>
                            </div>
                            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', paddingBottom: '4px' }}>
                              <span style={{ fontSize: '0.9rem', color: 'var(--text-muted)' }}>Overall Promotion Multiplication Lift:</span>
                              <strong style={{ fontSize: '1.5rem', color: '#10b981' }}>{seasonalData.promo_lift.lift_multiplier.toFixed(2)}x boost</strong>
                            </div>
                          </div>
                        </div>
                      </div>
                    </>
                  ) : (
                    <div className="loading-spinner-container">
                      <div className="loading-spinner"></div>
                      <span>Calculating seasonal curves and event lifts...</span>
                    </div>
                  )}
                </div>
              )}

              {/* TAB 5: AI CHATBOT ASSISTANT */}
              {activeTab === 'chatbot' && (
                <div className="glass-card chat-container-panel">
                  {/* Messages list */}
                  <div className="chat-messages">
                    {chatHistory.map((msg, i) => (
                      <div key={i} className={`chat-message-bubble ${msg.role}`}>
                        {renderMarkdown(msg.content)}
                      </div>
                    ))}
                    {isTyping && (
                      <div className="chat-message-bubble assistant">
                        <div className="typing-indicator">
                          <div className="typing-dot"></div>
                          <div className="typing-dot"></div>
                          <div className="typing-dot"></div>
                        </div>
                      </div>
                    )}
                    <div ref={chatEndRef} />
                  </div>

                  {/* Suggestions box */}
                  <div className="chat-suggestions">
                    <button 
                      className="suggestion-btn"
                      onClick={() => handleChatSend("Which products should be restocked first?")}
                      disabled={isTyping}
                    >
                      Which products should be restocked first?
                    </button>
                    <button 
                      className="suggestion-btn"
                      onClick={() => handleChatSend("Why are sales expected to increase next month?")}
                      disabled={isTyping}
                    >
                      Why are sales expected to increase next month?
                    </button>
                    <button 
                      className="suggestion-btn"
                      onClick={() => handleChatSend("What inventory risks exist for the upcoming summer?")}
                      disabled={isTyping}
                    >
                      What inventory risks exist for the upcoming summer?
                    </button>
                    <button 
                      className="suggestion-btn"
                      onClick={() => handleChatSend("Generate a weekly sales forecast report.")}
                      disabled={isTyping}
                    >
                      Generate a weekly sales forecast report.
                    </button>
                  </div>

                  {/* Input panel */}
                  <div className="chat-input-row">
                    <input 
                      type="text" 
                      className="chat-input"
                      placeholder="Ask the AI about restocking, forecasting, sales lifts, or generate summaries..."
                      value={chatQuery}
                      onChange={(e) => setChatQuery(e.target.value)}
                      onKeyDown={(e) => e.key === 'Enter' && handleChatSend()}
                      disabled={isTyping}
                    />
                    <button 
                      className="send-btn"
                      onClick={() => handleChatSend()}
                      disabled={isTyping || !chatQuery.trim()}
                    >
                      <Send size={16} />
                      Ask AI
                    </button>
                  </div>
                </div>
              )}

              {/* TAB 6: EXECUTIVE REPORTS */}
              {activeTab === 'reports' && (
                <div className="report-layout">
                  <div className="report-action-bar">
                    <button 
                      className="action-btn secondary"
                      onClick={loadReport}
                      disabled={isLoadingReport}
                    >
                      <RefreshCw className={isLoadingReport ? 'spin' : ''} size={14} />
                      Regenerate Report
                    </button>
                    <button 
                      className="action-btn"
                      onClick={() => {
                        window.print();
                      }}
                      disabled={isLoadingReport || !reportMarkdown}
                    >
                      <Download size={14} />
                      Print / Save as PDF
                    </button>
                  </div>

                  {isLoadingReport ? (
                    <div className="loading-spinner-container" style={{ height: '400px' }}>
                      <div className="loading-spinner"></div>
                      <span>Analyzing forecasting trends and generating executive business report...</span>
                    </div>
                  ) : (
                    <div className="report-paper">
                      {reportMarkdown ? (
                        renderMarkdown(reportMarkdown)
                      ) : (
                        <div style={{ textAlign: 'center', color: '#64748b', paddingTop: '100px' }}>
                          No report content loaded. Click Regenerate to fetch.
                        </div>
                      )}
                    </div>
                  )}
                </div>
              )}
            </>
          )}
        </div>
      </main>
    </div>
  );
}
