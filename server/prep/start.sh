#!/bin/bash
# O-GMIT Brique 2 - Start script

# Lancer l'API en background (port 9002)
uvicorn main:app --host 0.0.0.0 --port 9002 --reload &

# Lancer le dashboard Streamlit (port 8502)
streamlit run dashboard.py --server.port 8502 --server.address 0.0.0.0 --server.headless true
