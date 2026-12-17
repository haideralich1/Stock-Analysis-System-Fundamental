# analyzer.py
import re
import math
import time
import logging
from edgar_fetcher import build_edgar_metrics

try:
    import yfinance as yf
    _HAS_YF = True
except ImportError:
    _HAS_YF = False
    yf = None

logger = logging.getLogger(__name__)

class InvalidTickerError(Exception):
    pass

def _validate_us_ticker(ticker):
    if not ticker:
        return False, "Please enter a ticker."
    if not re.fullmatch(r"[A-Z]{1,5}([.\-][A-Z]{1,2})?", ticker):
        return False, f"'{ticker}' is not a US-listed ticker."
    return True, None

_YF_CACHE = {}
_YF_CACHE_TTL = 6 * 3600

def _sane(value, upper_bound, allow_zero=True, allow_negative=True):
    if value is None: return None
    try: v = float(value)
    except (TypeError, ValueError): return None
    if not math.isfinite(v): return None
    if v < 0 and not allow_negative: return None
    if v == 0 and not allow_zero: return None
    if abs(v) > upper_bound: return None
    return v

def _fetch_yfinance_ratios(ticker):
    now = time.time()
    cached = _YF_CACHE.get(ticker)
    if cached and (now - cached[0]) < _YF_CACHE_TTL:
        return cached[1]

    result = {"pe": None, "pb": None, "ps": None, "price": None, "eps": None}
    if not _HAS_YF:
        _YF_CACHE[ticker] = (now, result)
        return result

    try:
        info = yf.Ticker(ticker).info or {}
    except Exception:
        _YF_CACHE[ticker] = (now, result)
        return result

    result["pe"] = _sane(info.get("trailingPE"), 500, allow_negative=True, allow_zero=False)
    result["pb"] = _sane(info.get("priceToBook"), 500, allow_negative=True, allow_zero=False)
    result["ps"] = _sane(info.get("priceToSalesTrailing12Months"), 500, allow_negative=False, allow_zero=False)
    
    price = info.get("currentPrice") or info.get("regularMarketPrice") or info.get("previousClose")
    result["price"] = _sane(price, 1_000_000, allow_negative=False, allow_zero=False)
    result["eps"] = _sane(info.get("trailingEps"), 10000, allow_negative=True, allow_zero=False)

    _YF_CACHE[ticker] = (now, result)
    return result

def _ticker_exists(built, ticker):
    if not built: return False
    company = (built.get("company") or "").strip().upper()
    no_name = (not company) or (company == ticker.upper())
    all_unknown = all(m["status"] == "unknown" for m in built.get("metrics", []))
    return not (no_name and all_unknown)

def _assemble_metrics(**kwargs):
    metrics = []
    def add(label, value, status, display, what, why, category):
        metrics.append({
            "label": label, "value": value, "status": status, "display": display, 
            "what": what, "why": why, "category": category
        })

    
    # P/E
    pe = kwargs.get('pe')
    if pe is not None:
        status, why = ("good", "Cheap") if pe < 15 else ("ok", "Fair") if pe <= 25 else ("bad", "Expensive")
        add("P/E Ratio", pe, status, f"{pe:.2f}", "Price to Earnings.", why, "Value")
    else:
        add("P/E Ratio", None, "unknown", "N/A", "Price to Earnings.", "Not available.", "Value")

    # P/B
    pb = kwargs.get('pb')
    if pb is not None:
        status, why = ("good", "Below book value") if pb < 1 else ("ok", "Reasonable") if pb <= 3 else ("bad", "Expensive")
        add("P/B Ratio", pb, status, f"{pb:.2f}", "Price to Book.", why, "Value")
        
    # P/S
    ps = kwargs.get('ps')
    if ps is not None:
        status, why = ("good", "Cheap") if ps < 2 else ("ok", "Reasonable") if ps <= 5 else ("bad", "Expensive")
        add("P/S Ratio", ps, status, f"{ps:.2f}", "Price to Sales.", why, "Value")

    # P/FCF
    price, fcf, shares = kwargs.get('price'), kwargs.get('fcf'), kwargs.get('shares_outstanding')
    pfcf = None
    if price and fcf and shares and shares > 0:
        fcf_per_share = fcf / shares
        if fcf_per_share > 0:
            pfcf = price / fcf_per_share
            status, why = ("good", "Cheap cash flow") if pfcf < 15 else ("ok", "Fair cash flow") if pfcf <= 25 else ("bad", "Expensive cash flow")
            add("P/FCF Ratio", pfcf, status, f"{pfcf:.2f}", "Price to Free Cash Flow.", why, "Value")

    # PEG Ratio
    eps_growth = kwargs.get('eps_growth')
    peg = None
    if pe and eps_growth and eps_growth > 0:
        peg = pe / eps_growth
        status, why = ("good", "Undervalued relative to growth") if peg < 1 else ("ok", "Fair") if peg <= 2 else ("bad", "Expensive relative to growth")
        add("PEG Ratio", peg, status, f"{peg:.2f}", "P/E to Growth.", why, "Value")


    # ROE
    ni, equity, assets = kwargs.get('net_income'), kwargs.get('total_equity'), kwargs.get('total_assets')
    if ni is not None and equity and equity > 0:
        roe = (ni / equity) * 100
        status, why = ("good", "Excellent returns") if roe > 15 else ("ok", "Decent returns") if roe >= 10 else ("bad", "Poor returns")
        add("Return on Equity (ROE)", roe, status, f"{roe:.1f}%", "Net Income / Shareholder Equity.", why, "Quality")

    # ROA
    if ni is not None and assets and assets > 0:
        roa = (ni / assets) * 100
        status, why = ("good", "Efficient asset use") if roa > 5 else ("ok", "Average efficiency") if roa >= 2 else ("bad", "Inefficient")
        add("Return on Assets (ROA)", roa, status, f"{roa:.1f}%", "Net Income / Total Assets.", why, "Quality")

    # Margins
    rev, gp, op_inc = kwargs.get('revenue'), kwargs.get('gross_profit'), kwargs.get('operating_income')
    if gp and rev and rev > 0:
        gm = (gp / rev) * 100
        status, why = ("good", "Strong pricing power") if gm > 40 else ("ok", "Average") if gm >= 20 else ("bad", "Low margin")
        add("Gross Margin", gm, status, f"{gm:.1f}%", "Gross Profit / Revenue.", why, "Quality")
    
    if op_inc and rev and rev > 0:
        om = (op_inc / rev) * 100
        status, why = ("good", "Efficient operations") if om > 15 else ("ok", "Average") if om >= 5 else ("bad", "Struggling operations")
        add("Operating Margin", om, status, f"{om:.1f}%", "Operating Income / Revenue.", why, "Quality")
        
    if ni and rev and rev > 0:
        nm = (ni / rev) * 100
        status, why = ("good", "Profitable") if nm > 10 else ("ok", "Thin profit") if nm >= 3 else ("bad", "Barely profitable")
        add("Net Margin", nm, status, f"{nm:.1f}%", "Net Income / Revenue.", why, "Quality")

    # Liquidity & Solvency
    ca, cl = kwargs.get('current_assets'), kwargs.get('current_liab')
    if ca and cl and cl > 0:
        cr = ca / cl
        status, why = ("good", "Strong liquidity") if cr > 2 else ("ok", "Adequate") if cr >= 1 else ("bad", "Liquidity risk")
        add("Current Ratio", cr, status, f"{cr:.2f}", "Current Assets / Current Liabilities.", why, "Quality")

    inv = kwargs.get('inventory')
    if ca and cl and cl > 0:
        quick_ratio = (ca - (inv or 0)) / cl
        status, why = ("good", "Strong quick liquidity") if quick_ratio > 1.5 else ("ok", "Adequate") if quick_ratio >= 1 else ("bad", "Low quick liquidity")
        add("Quick Ratio", quick_ratio, status, f"{quick_ratio:.2f}", "(Assets - Inventory) / Liabilities.", why, "Quality")

    debt = kwargs.get('total_debt')
    if debt is not None and equity and equity > 0:
        de = debt / equity
        status, why = ("good", "Low debt") if de < 1 else ("ok", "Moderate debt") if de <= 2 else ("bad", "High debt")
        add("Debt / Equity", de, status, f"{de:.2f}", "Total Debt / Shareholder Equity.", why, "Quality")

    int_exp = kwargs.get('interest_expense')
    if op_inc and int_exp and int_exp > 0:
        int_cov = op_inc / int_exp
        status, why = ("good", "Easily covers debt") if int_cov > 5 else ("ok", "Adequate coverage") if int_cov >= 2 else ("bad", "Struggling to pay interest")
        add("Interest Coverage", int_cov, status, f"{int_cov:.1f}x", "Operating Income / Interest Expense.", why, "Quality")

    
    rev_growth = kwargs.get('rev_growth')
    if rev_growth is not None:
        status, why = ("good", "Growing fast") if rev_growth > 10 else ("ok", "Growing") if rev_growth >= 0 else ("bad", "Shrinking")
        add("Revenue Growth", rev_growth, status, f"{rev_growth:.1f}%", "YoY Revenue change.", why, "Growth")

    eps_prev = kwargs.get('eps_prev')
    eps_curr = kwargs.get('eps')
    if eps_curr is not None and eps_prev is not None and eps_prev != 0:
        eps_growth = ((eps_curr / abs(eps_prev)) - 1) * 100 if eps_prev > 0 else None
        if eps_growth is not None:
            status, why = ("good", "Strong EPS growth") if eps_growth > 15 else ("ok", "Growing") if eps_growth >= 0 else ("bad", "EPS shrinking")
            add("EPS Growth", eps_growth, status, f"{eps_growth:.1f}%", "YoY EPS change.", why, "Growth")

    
    dy = kwargs.get('dy')
    if dy is not None:
        if dy <= 0.5: # Less than 0.5% is basically no dividend
            status, why = "bad", "No meaningful dividend."
        elif 0.5 < dy < 2: # Between 0.5% and 2% is low
            status, why = "ok", "Very low yield. More of a growth stock."
        elif 2 <= dy <= 6: # 2% to 6% is the sweet spot
            status, why = "good", "Healthy yield."
        else: # > 6% is risky (could be a dividend trap)
            status, why = "bad", "Very high yield. Check if it's safe."
        add("Dividend Yield", dy, status, f"{dy:.2f}%", "Annual Dividend / Price.", why, "Dividend")

    payout = kwargs.get('payout')
    if payout is not None:
        if payout <= 0:
            status, why = "bad", "No dividend paid."
        elif payout <= 80:
            status, why = "good", "Well covered."
        elif payout <= 200:
            status, why = "ok", "Covered, but high."
        else:
            status, why = "bad", "Unsustainable."
        add("Payout Ratio", payout, status, f"{payout:.1f}%", "Dividend / EPS.", why, "Dividend")

    return {"company": kwargs.get('company'), "price": kwargs.get('price'), "metrics": metrics}

def analyze_ticker(ticker: str) -> dict:
    ticker = ticker.upper().strip()
    ok, err = _validate_us_ticker(ticker)
    if not ok: raise InvalidTickerError(err)

    edgar = build_edgar_metrics(ticker)
    if not edgar: raise InvalidTickerError(f"'{ticker}' has no SEC EDGAR data.")

    yf_data = _fetch_yfinance_ratios(ticker)
    price = yf_data["price"]
    
    ni = edgar.get("net_income")
    equity = edgar.get("total_equity")
    revenue = edgar.get("revenue")
    shares = edgar.get("shares_outstanding")
    eps_edgar = edgar.get("eps")
    op_inc = edgar.get("operating_income")

    market_cap = (price * shares) if price and shares and shares > 0 else None

    pe = yf_data["pe"] or (market_cap / ni if market_cap and ni and ni != 0 else None)
    pb = yf_data["pb"] or (market_cap / equity if market_cap and equity and equity != 0 else None)
    ps = yf_data["ps"] or (market_cap / revenue if market_cap and revenue and revenue > 0 else None)

    edgar_div_ps = edgar.get("dividend_per_share", 0.0)
    edgar_total_paid = edgar.get("total_dividends_paid", 0.0)
    dy, payout = 0.0, 0.0

    if edgar_div_ps > 0 or edgar_total_paid > 0:
        if price and price > 0:
            div_rate = edgar_div_ps if edgar_div_ps > 0 else (edgar_total_paid / shares if shares else 0)
            dy = (div_rate / price) * 100
        else:
            div_rate = edgar_div_ps if edgar_div_ps > 0 else (edgar_total_paid / shares if shares else 0)
            
        calc_eps = eps_edgar or yf_data.get("eps")
        if calc_eps and calc_eps != 0:
            payout = (div_rate / calc_eps) * 100  

    eps_growth = None
    if eps_edgar is not None and edgar["eps_prev"] is not None and edgar["eps_prev"] != 0:
        eps_growth = ((eps_edgar / abs(edgar["eps_prev"])) - 1) * 100 if edgar["eps_prev"] > 0 else None

    built = _assemble_metrics(
        company=edgar["company"], price=price, pe=pe, pb=pb, ps=ps,
        current_assets=edgar["current_assets"], current_liab=edgar["current_liab"],
        total_debt=edgar["total_debt"], total_equity=equity, total_assets=edgar["total_assets"],
        fcf=edgar["fcf"], net_income=ni, rev_growth=edgar["rev_growth"],
        operating_income=op_inc, gross_profit=edgar["gross_profit"],
        interest_expense=edgar["interest_expense"], inventory=edgar["inventory"],
        shares_outstanding=shares, eps=eps_edgar, eps_prev=edgar["eps_prev"],
        dy=dy, payout=payout,
        revenue=revenue,       
        eps_growth=eps_growth   
    )

    if not _ticker_exists(built, ticker):
        raise InvalidTickerError(f"'{ticker}' doesn't appear to be valid.")

    metrics = built["metrics"]
    metrics.sort(key=lambda x: x['category'])
    
    categories = ["Value", "Quality", "Growth", "Dividend"]
    factor_scores = {}
    
    for cat in categories:
        cat_metrics = [m for m in metrics if m["category"] == cat]
        
        valid_metrics = [m for m in cat_metrics if m["status"] != "unknown"]
        
        if valid_metrics:
            points = sum({"good": 2, "ok": 1, "bad": 0}[m["status"]] for m in valid_metrics)
            max_points = 2 * len(valid_metrics)
            factor_scores[cat] = round((points / max_points) * 100)
        else:
            factor_scores[cat] = None 

    valid_factor_scores = [s for s in factor_scores.values() if s is not None]
    if valid_factor_scores:
        score = round(sum(valid_factor_scores) / len(valid_factor_scores))
    else:
        score = 0

    if score >= 70: rating, summary = "Good", "Healthy fundamentals."
    elif score >= 40: rating, summary = "Mid", "Mixed picture."
    else: rating, summary = "Bad", "Several red flags."

    return {
        "ticker": ticker,
        "company": built["company"],
        "price": price,
        "overall": {"score": score, "rating": rating, "summary": summary},
        "factor_scores": factor_scores,
        "metrics": metrics,
    }