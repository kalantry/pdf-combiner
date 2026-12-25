@echo off
where py >nul 2>nul && (set PY=py) || (set PY=python)
if not exist .venv %PY% -m venv .venv
call .venv\Scripts\activate
python -m pip install -q --upgrade pip
python -m pip install -q -r requirements.txt
python app.py
