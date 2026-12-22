# FinOps Cloud Spend Intelligence prototype

## Run locally
1. Install Python 3.10 or newer.
2. Open a terminal in this folder.
3. Run `python -m venv venv`
4. Activate it:
   - macOS/Linux: `source venv/bin/activate`
   - Windows: `venv\Scripts\activate`
5. Run `pip install -r requirements.txt`
6. Run `python app.py`
7. Open http://127.0.0.1:5000

## Demo account
- Email: admin@example.com
- Password: admin123

The SQLite database is created automatically on first run and seeded with sample data.
Upload `sample_data.csv` from the dashboard to test importing.

## CSV format
Required columns: `date,service,region,tag,cost,utilization`
- Date: YYYY-MM-DD
- Cost: non-negative number
- Utilization: number from 0 to 100

Uploading a CSV replaces the current dataset for the signed-in demo account.

## Important limitations
This is a local academic prototype. It does not connect to AWS, Azure or Google Cloud billing APIs.
The potential savings figure is a simple illustrative heuristic (20% of cost for services below
50% average reported utilization), not a verified saving. Do not deploy this development version
publicly; set a strong secret key and add production security controls first.
