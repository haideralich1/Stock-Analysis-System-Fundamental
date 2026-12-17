# Stock Analysis System (SAS)

Ever look up a stock and see 50 different numbers — P/E, ROE, Free Cash Flow, Debt/Equity — and have no idea which ones actually matter or what any of them mean? That's what this app is for.

You type in a US stock ticker (like `AAPL`, `KO`, `TSLA`). The app grabs the company's real annual financial filings straight from **SEC EDGAR** (the official government database companies have to file with) and pulls the current stock price from Yahoo Finance. Then it does the math for you, translates every number into plain English, and gives the whole stock a **Good / Mid / Bad** rating.

No signup, no API keys, no cloud server, no tracking. It just runs locally on your computer at `http://127.0.0.1:5000`.

---

## What you actually get when you use it

When you search a ticker, it breaks the company down into **4 main buckets** and scores each one out of 100:

### 1. Value — Is the stock cheap or expensive?
Checks whether you're paying a crazy price for the company's profits, sales, assets, and cash flow.
- Uses **P/E**, **P/B**, **P/S**, **P/FCF**, and **PEG**.
- Tells you whether it's cheap, fair, or overpriced compared to standard benchmarks.

### 2. Quality — Is this a solid business or held together with duct tape?
Checks if the company actually makes money, keeps decent profit margins, has enough cash to pay short-term bills, and isn't drowning in debt.
- Uses **ROE**, **ROA**, **Gross / Operating / Net Margins**, **Current Ratio**, **Quick Ratio**, **Debt / Equity**, and **Interest Coverage**.
- Shows you if they're efficiently turning sales into real profit or barely scraping by.

### 3. Growth — Are sales and profits going up or shrinking?
Compares this year's numbers to last year's.
- Uses **Revenue Growth** and **EPS (Earnings Per Share) Growth**.
- Tells you if the business is expanding, flatlining, or going backwards.

### 4. Dividend — If they pay you cash, is it safe?
If the company pays dividends, checks how much you get and whether they can actually afford to keep paying it.
- Uses **Dividend Yield** and **Payout Ratio**.
- Flags dividend traps (super high yield that's about to get cut) and checks if earnings easily cover the payout.
- If the company doesn't pay a dividend at all, it doesn't punish the score — it just skips this category.

### Overall Rating
Averages the valid category scores into one number out of 100:
- **70–100 → Good** — fundamentals look healthy.
- **40–69 → Mid** — mixed bag, some good parts, some warning signs.
- **0–39 → Bad** — multiple red flags.

---

## How the result page explains itself

It doesn't just slap `P/E: 12.4` on the screen and leave you guessing.

Every single metric card shows:
1. **The label & number** (e.g., `Debt / Equity — 0.45`).
2. **What the formula actually is** (e.g., "Total Debt / Shareholder Equity").
3. **Why it got that color/score** (e.g., "Good — Low debt").

If a metric can't be calculated — for example, P/E for a company that's currently losing money, or P/FCF if free cash flow is negative — it just shows `N/A` and leaves it out of the score instead of breaking the math.

---

## Screenshots

| Home | Result |
|------|--------|
| ![home](docs/screenshots/home.jpeg) | ![result](docs/screenshots/result.jpeg) |

---

## How to run it (Windows — no Python needed)

`SAS.exe` is included right in this repo.

1. Download or clone this repo to your PC.
2. Open the folder.
3. Double-click **`SAS.exe`**.
4. A black terminal window opens, and after a second or two your browser automatically opens to `http://127.0.0.1:5000`.
5. Type a ticker (like `AAPL`) and hit Analyze.
6. When you're done, close the black terminal window to stop the local server.

**About the `.env` file:**  
SEC EDGAR requires a contact email in the request header so they know who's hitting their servers. The repo already includes `.env` with `EDGAR_EMAIL=example@gmail.com`, so it works immediately out of the box. You don't have to touch it, but if you want to be polite you can open `.env` in Notepad and put your own email address.

---

## How to run from source (Developers)

If you have Python installed and want to run the raw scripts or edit the code:

### Quick way
```powershell
git clone https://github.com/haideralich1/Stock-Analysis-System-Fundamental.git
cd Stock-Analysis-System-Fundamental
python run.py