@echo off
REM One-time setup for Windows. Double-click or run from Command Prompt in this folder.
python -m venv venv
call venv\Scripts\activate
pip install -r requirements.txt
python manage.py migrate
python manage.py seed_data
echo.
echo Setup complete. Start the server with:  venv\Scripts\activate  then  python manage.py runserver
pause
