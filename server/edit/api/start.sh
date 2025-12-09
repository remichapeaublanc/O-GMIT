#!/bin/bash
# O-GMIT Brique 4 - Start script

# Lancer l'API en background (port 9004)
uvicorn main:app --host 0.0.0.0 --port 9004 --reload &

# Lancer le dashboard Streamlit (port 8504)
streamlit run dashboard.py --server.port 8504 --server.address 0.0.0.0 --server.headless true
