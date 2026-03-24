import mysql.connector
import json
import os
import logging

# Load configuration
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
CONFIG_PATH = os.path.join(BASE_DIR, 'config', 'config.json')

with open(CONFIG_PATH) as f:
    config = json.load(f).get('mysql', {})

def get_db_connection():
    """Establishes and returns a MySQL connection."""
    try:
        conn = mysql.connector.connect(
            host=config.get('host', 'localhost'),
            user=config.get('user', 'root'),
            password=config.get('password', ''),
            database=config.get('database', 'algo_trading')
        )
        return conn
    except mysql.connector.Error as err:
        logging.error(f"Error connecting to MySQL: {err}")
        return None
