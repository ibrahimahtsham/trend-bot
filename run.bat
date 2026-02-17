@echo off
REM Check for .venv folder
IF NOT EXIST .venv (
    python -m venv .venv
)
REM Always install requirements
call .venv\Scripts\activate
pip install --upgrade pip
pip install -r requirements.txt
REM Run Streamlit app
streamlit run main.py
