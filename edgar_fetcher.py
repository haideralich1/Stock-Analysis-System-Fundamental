import os
import pandas as pd
from dotenv import load_dotenv
from edgar import Company, set_identity

load_dotenv()

_IDENTITY_SET = False

def _ensure_identity():
    global _IDENTITY_SET
    if _IDENTITY_SET:
        return
    email = os.getenv("EDGAR_EMAIL")
    if not email:
        raise RuntimeError(
            "EDGAR_EMAIL is not set.\n"
            "Copy .env.example to .env and set EDGAR_EMAIL to your own email.\n"
            "SEC EDGAR requires a contact email per their Fair Access policy."
        )
    set_identity(email)
    _IDENTITY_SET = True


def build_edgar_metrics(ticker):
    _ensure_identity()
    try:
        company = Company(ticker)
        financials = company.get_financials()
        
        if not financials:
            return None

        metrics = financials.get_financial_metrics()
        income_stmt = company.income_statement(periods=2, as_dataframe=True)
        balance_sheet = company.balance_sheet(periods=1, as_dataframe=True)
        cash_flow = company.cash_flow_statement(periods=1, as_dataframe=True)
        
        def get_period_values(df, label):
            if df is None or df.empty or label not in df.index:
                return []
            row = df.loc[label]
            if isinstance(row, pd.DataFrame):
                row = row.iloc[0]
            period_cols = [col for col in df.columns if isinstance(col, str) and "FY" in col]
            period_cols.sort(reverse=True)
            values = []
            for col in period_cols:
                val = row[col]
                if pd.notna(val):
                    try:
                        clean_val = float(str(val).replace(',', '').replace('$', '').strip())
                        values.append(clean_val)
                    except ValueError:
                        pass
            return values

        def get_first_val(df, label):
            vals = get_period_values(df, label)
            return vals[0] if vals else None

        revenue = metrics.get('revenue')
        operating_income = metrics.get('operating_income')
        net_income = metrics.get('net_income')
        fcf = metrics.get('free_cash_flow')
        total_assets = metrics.get('total_assets')
        total_equity = metrics.get('stockholders_equity')
        current_assets = metrics.get('current_assets')
        current_liab = metrics.get('current_liabilities')
        shares = metrics.get('shares_outstanding_diluted') or metrics.get('shares_outstanding_basic')
        
        gross_profit = get_first_val(income_stmt, "GrossProfit")
        inventory = get_first_val(balance_sheet, "InventoryNet")
        
        interest_expense = get_first_val(income_stmt, "InterestExpense")
        if interest_expense is None:
            interest_expense = get_first_val(income_stmt, "InterestExpenseNonoperating")

        # --- DEBT ---
        lt_current = get_first_val(balance_sheet, "LongTermDebtCurrent") or 0
        lt_noncurrent = get_first_val(balance_sheet, "LongTermDebtNoncurrent") or 0
        total_debt = lt_current + lt_noncurrent
        if total_debt == 0:
            total_debt = None

        # --- EPS & GROWTH ---
        eps_vals = get_period_values(income_stmt, "EarningsPerShareDiluted")
        if not eps_vals:
            eps_vals = get_period_values(income_stmt, "EarningsPerShareBasic")
        eps = eps_vals[0] if eps_vals else None
        eps_prev = eps_vals[1] if len(eps_vals) > 1 else None

        rev_growth = None
        rev_vals = get_period_values(income_stmt, "RevenueFromContractWithCustomerExcludingAssessedTax") or \
                   get_period_values(income_stmt, "Revenues") or \
                   get_period_values(income_stmt, "SalesRevenueNet")
        if len(rev_vals) >= 2 and rev_vals[1] > 0:
            rev_growth = ((rev_vals[0] / rev_vals[1]) - 1) * 100

        # --- DIVIDENDS ---
        dividend_per_share = 0.0
        for tag in ["CommonStockDividendsPerShareDeclared", "CommonStockDividendsPerShareCashPaid"]:
            vals = get_period_values(income_stmt, tag)
            if vals:
                dividend_per_share = vals[0]
                break
                
        total_dividends_paid = 0.0
        for tag in ["PaymentsOfDividendsCommonStock", "PaymentsOfDividends"]:
            vals = get_period_values(cash_flow, tag)
            if vals:
                total_dividends_paid = abs(vals[0])
                break

        return {
            "company": company.name,
            "price": None, "pe": None, "pb": None, "ps": None, "dy": None,
            "current_assets": current_assets,
            "current_liab": current_liab,
            "total_debt": total_debt,
            "total_equity": total_equity,
            "total_assets": total_assets,
            "fcf": fcf,
            "net_income": net_income,
            "operating_income": operating_income,
            "gross_profit": gross_profit,
            "interest_expense": interest_expense,
            "inventory": inventory,
            "rev_growth": rev_growth,
            "shares_outstanding": shares,
            "revenue": revenue,
            "eps": eps,
            "eps_prev": eps_prev,
            "dividend_per_share": dividend_per_share,
            "total_dividends_paid": total_dividends_paid,
        }
    except Exception as e:
        print(f"Error fetching {ticker}: {e}")
        return None