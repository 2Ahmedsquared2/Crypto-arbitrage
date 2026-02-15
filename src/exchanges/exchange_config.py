import ccxt
import os
from dotenv import load_dotenv

load_dotenv()

EXCHANGES = {
    'binance': {
        'class': ccxt.binance,
        'config': {
            'enableRateLimit': True,
            'options': {'defaultType': 'spot'},
        }
    },
    'coinbase': {
        'class': ccxt.coinbase,
        'config': {'enableRateLimit': True}
    },
    'kraken': {
        'class': ccxt.kraken,
        'config': {'enableRateLimit': True}
    },
    'bitstamp': {
        'class': ccxt.bitstamp,
        'config': {'enableRateLimit': True}
    },
}

def get_exchange(name):
    """Initialize exchange connection"""
    if name not in EXCHANGES:
        raise ValueError(f"Unknown exchange: {name}")
    
    exchange_info = EXCHANGES[name]
    exchange = exchange_info['class'](exchange_info['config'])
    
    # Add API keys if needed (for private endpoints)
    # exchange.apiKey = os.getenv(f'{name.upper()}_API_KEY')
    # exchange.secret = os.getenv(f'{name.upper()}_SECRET')
    
    return exchange
