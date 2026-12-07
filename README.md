# UTHAYAM CAFE – Sales, Stock & Accounts

Simple daily tool for the cafe owner: record items sold, keep stock, note expenses, see profit or loss.
Django + SQLite3 + Bootstrap 5 + AOS + Chart.js. All libraries are bundled in `static/vendor`, so it works **without internet**.

## First-time setup (Windows PowerShell)

Install Python 3.10 or newer from python.org (tick "Add python.exe to PATH"). Then:

```powershell
cd path\to\uthayam_cafe
python -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
python manage.py migrate
python manage.py seed_data
python manage.py runserver
```

Open http://127.0.0.1:8000/

If PowerShell blocks the activate script, run once:
`Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`

Optional: `python manage.py seed_data --demo` adds 10 days of practice sales so you can see the charts.
Optional: `python manage.py createsuperuser` to use the admin page at /admin/.

## Every day
Double-click `start_cafe.bat` (starts the server and opens the browser). Close the black window to stop it.
Data stays in `db.sqlite3` between restarts. Back it up from Settings > Download backup.

## How it works
- **Sales**: pick quantity, press Add sale. Price is saved with the sale. Stock reduces by the item's recipe. A sale that would make stock negative is refused. Wrong entry? Press Undo and stock returns.
- **Products**: add/edit/hide/remove. Removing keeps past sales.
- **Stock**: Add stock (with amount paid to keep costs accurate), Update count, Remove, Record wastage, History, minimum levels.
- **Recipes**: what one item uses (Tea = 10 g tea powder + 100 ml milk + 10 g sugar). Snacks: pick the finished item, quantity 1. No recipe = stock is not touched.
- **Profit** = Sales − cost of stock actually used − running expenses (rent, electricity, other) − wastage.
  Ingredient purchases are never subtracted again.
- Weeks run Monday to Sunday. Expenses count on the date entered, so enter monthly rent once on the day you pay it.

## Run the automated checks
```powershell
python manage.py test
```
