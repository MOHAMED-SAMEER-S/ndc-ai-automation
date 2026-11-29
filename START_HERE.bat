@echo off
cd /d "%~dp0"
echo === New Dimensional Contracting - Operations control room ===
if not exist .venv (
  echo First run: creating virtual environment...
  python -m venv .venv || (echo Python not found. Install Python 3.11+ and tick "Add to PATH". & pause & exit /b 1)
)
call .venv\Scripts\activate.bat
if not exist .venv\installed.flag (
  echo First run: installing packages - about 1 minute, only once...
  pip install -q -r requirements.txt || (echo Install failed. & pause & exit /b 1)
  echo ok> .venv\installed.flag
)
if not exist .env copy .env.example .env >nul
if /i "%~1"=="test" (
  echo Running tests...
  python -m pytest -q
)
echo Starting dashboard - your browser will open.
streamlit run dashboard.py
pause
