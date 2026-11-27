#!/bin/sh
# One-time setup for macOS / Linux. Run:  sh setup_mac_linux.sh
python3 -m venv venv
. venv/bin/activate
pip install -r requirements.txt
python manage.py migrate
python manage.py seed_data
echo ""
echo "Setup complete. Start the server with:  . venv/bin/activate  then  python manage.py runserver"
