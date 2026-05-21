# Configuration settings for Powerstar Staff Portal

# Flask Configuration
DEBUG = True
TESTING = False

# Database
DATABASE_PATH = 'powerstar.db'

# Session Configuration
PERMANENT_SESSION_LIFETIME = 86400  # 24 hours in seconds
SESSION_COOKIE_SECURE = False  # Set to True in production with HTTPS
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = 'Lax'

# Security
SECRET_KEY = 'your-secret-key-change-this'  # CHANGE THIS IN PRODUCTION

# Server
HOST = 'localhost'
PORT = 5000
