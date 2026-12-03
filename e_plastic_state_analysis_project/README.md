# E-Plastic Analytics Hub — State-wise Analysis Update

## Features added
- Login and account creation pages (`/login`, `/register`) with salted PBKDF2 password hashes.
- State-wise analysis page (`/state-analysis`) with state and year filters.
- CSV, XLSX and XLS dataset upload support.
- Dynamic data table, metric totals, and a chart based only on uploaded rows matching the chosen state and year.
- Browser-side analysis history saved in `localStorage` (up to 12 recent unique analyses), with Run Again and Clear History controls.
- Existing dashboard pages and PDF/download routes retained.

## Run locally
1. Install Python 3.10+.
2. Open a terminal in this project folder.
3. Install dependencies:
   `pip install -r requirements.txt`
4. Start the server:
   `python app.py`
5. Visit `http://127.0.0.1:5000` and create an account.

## Required upload columns
Your CSV or Excel workbook must include these exact column names:
- `State`
- `Year`
- `Plastic_Waste_Tons`

Optional numeric columns include `E_Waste_Generated_Tons`, `Recycled_Tons`, and `Landfilled_Tons`. Extra columns are displayed in the results table. Data and chart values are calculated from the uploaded file; no fixed state/year values are added.

## Browser history
Analysis history is stored in the current browser profile's `localStorage`. It is device/browser-specific and can be cleared from the analysis page or by clearing site data. It is not a shared database and may disappear if browser storage is cleared.

## Demo/security notes
This is a local academic project. For public deployment, configure a stable secret key using `FLASK_SECRET_KEY`, use HTTPS, add CSRF protection and rate limiting, and use a production database and server. The bundled example dataset does not contain a `State` column, so upload your state-wise dataset before using state analysis.


## Included sample state-wise CSV
The project includes `data/sample_statewise_e_plastic_waste.csv`, covering all 28 states and 8 union territories for 2018–2026. It contains `State`, `Year`, `Country`, `E_Waste_Generated_Tons`, `Plastic_Waste_Tons`, `Recycled_Tons`, and `Landfilled_Tons`.

**Academic demo notice:** These rows are synthetic illustrative values generated for testing the filters, charts, and tables. They are not official government statistics. Replace them with verified data before using the dashboard for research or reporting. This file is also the default dataset when no CSV has been uploaded.
