#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
🧠 Brain Tunnel - Ultimate Power AI Backtest v9.0
موتور اصلی - بدون تغییر
"""

import json
import time
import urllib.request
import urllib.error
import math
import sys
import subprocess
from datetime import datetime, timedelta
from threading import Thread, Lock
import random
import os

try:
    from flask import Flask, jsonify, request, Response
except ImportError:
    subprocess.check_call([sys.executable, "-m", "pip", "install", "flask", "requests", "-q"])
    from flask import Flask, jsonify, request, Response

app = Flask(__name__)

# ==================== تنظیمات ====================
HOST = "0.0.0.0"
PORT = int(os.environ.get('PORT', 5000))
TIMEOUT = 10
SLIPPAGE = 0.001
COMMISSION = 0.001

TOP_EXCHANGES = [
    {"name": "Binance", "priority": 1, "base_url": "https://api.binance.com", "klines_url": "/api/v3/klines?symbol={}&interval={}&limit={}", "timeframes": {'1m':'1m','5m':'5m','15m':'15m','30m':'30m','1h':'1h','4h':'4h','1d':'1d','1w':'1w','1M':'1M'}},
    {"name": "Bybit", "priority": 2, "base_url": "https://api.bybit.com", "klines_url": "/v5/market/kline?category=spot&symbol={}&interval={}&limit={}", "timeframes": {'1m':'1','5m':'5','15m':'15','30m':'30','1h':'60','4h':'240','1d':'D','1w':'W','1M':'M'}},
    {"name": "OKX", "priority": 3, "base_url": "https://www.okx.com", "klines_url": "/api/v5/market/candles?instId={}&bar={}&limit={}", "timeframes": {'1m':'1m','5m':'5m','15m':'15m','30m':'30m','1h':'1H','4h':'4H','1d':'1D','1w':'1W','1M':'1M'}},
    {"name": "KuCoin", "priority": 4, "base_url": "https://api.kucoin.com", "klines_url": "/api/v1/market/candles?symbol={}&type={}&limit={}", "timeframes": {'1m':'1min','5m':'5min','15m':'15min','30m':'30min','1h':'1hour','4h':'4hour','1d':'1day','1w':'1week','1M':'1month'}},
]

ALL_TIMEFRAMES = ['1m', '5m', '15m', '30m', '1h', '4h', '1d', '1w', '1M']
TOP_10_SYMBOLS = ['BTCUSDT','ETHUSDT','BNBUSDT','XRPUSDT','ADAUSDT','SOLUSDT','DOTUSDT','DOGEUSDT','AVAXUSDT','MATICUSDT']

STRATEGIES = ['combined', 'multi', 'trend', 'mean', 'breakout', 'smart']
STRATEGY_WEIGHTS = {
    'combined': 1.5,
    'multi': 1.0,
    'trend': 1.2,
    'mean': 0.8,
    'breakout': 1.0,
    'smart': 1.3
}

# ==================== کلاس حافظه ====================
class MemoryStore:
    def __init__(self):
        self.data = {}
        self.lock = Lock()
    
    def set(self, key, value, ttl=3600):
        with self.lock:
            self.data[key] = {
                'value': value,
                'expiry': time.time() + ttl
            }
    
    def get(self, key):
        with self.lock:
            if key in self.data:
                if self.data[key]['expiry'] > time.time():
                    return self.data[key]['value']
                else:
                    del self.data[key]
            return None
    
    def delete(self, key):
        with self.lock:
            if key in self.data:
                del self.data[key]

memory_store = MemoryStore()

# ==================== کلاس دمو ====================
class DemoTrading:
    def __init__(self):
        self.positions = {}
        self.trades = []
        self.balance = 10000
        self.initial_balance = 10000
        self.active = False
        self.symbols = TOP_10_SYMBOLS
        self.timeframes = ['15m', '1h', '4h']
        self.running = False
        self.exchange = 'Binance'
        self.lock = Lock()
        self.is_past_demo = False
        self.past_period = 0
        
    def start(self, balance, timeframes, symbols=None):
        with self.lock:
            self.balance = balance
            self.initial_balance = balance
            self.timeframes = timeframes if timeframes else ['15m', '1h', '4h']
            self.symbols = symbols if symbols else TOP_10_SYMBOLS
            self.positions = {}
            self.trades = []
            self.active = True
            self.running = True
            self.is_past_demo = False
            memory_store.set('demo_status', self.get_status(), 3600)
            return {"status": "started", "balance": self.balance, "symbols": self.symbols}
    
    def start_past_demo(self, balance, period_months, timeframes, symbols=None):
        with self.lock:
            self.balance = balance
            self.initial_balance = balance
            self.timeframes = timeframes if timeframes else ['1h', '4h', '1d']
            self.symbols = symbols if symbols else TOP_10_SYMBOLS
            self.positions = {}
            self.trades = []
            self.active = True
            self.running = True
            self.is_past_demo = True
            self.past_period = period_months
            memory_store.set('demo_status', self.get_status(), 3600)
            return {"status": "started", "balance": self.balance, "symbols": self.symbols, "period": period_months}
    
    def stop(self):
        with self.lock:
            self.running = False
            self.active = False
            self.is_past_demo = False
            memory_store.delete('demo_status')
            return {"status": "stopped"}
    
    def get_status(self):
        with self.lock:
            total_pnl = 0
            open_trades = []
            for symbol, pos in self.positions.items():
                if pos.get('active', False):
                    open_trades.append({
                        'symbol': symbol,
                        'entry': pos.get('entry', 0),
                        'current': pos.get('current_price', pos.get('entry', 0)),
                        'pnl': pos.get('pnl', 0),
                        'isLong': pos.get('isLong', True),
                        'sl': pos.get('sl', 0),
                        'tp': pos.get('tp', 0)
                    })
                    total_pnl += pos.get('pnl', 0)
            
            closed_trades = [t for t in self.trades if not t.get('active', True)]
            
            return {
                'balance': self.balance,
                'initialBalance': self.initial_balance,
                'totalPnl': total_pnl,
                'roi': ((self.balance - self.initial_balance) / self.initial_balance * 100) if self.initial_balance > 0 else 0,
                'openTrades': open_trades,
                'closedTrades': closed_trades[-50:],
                'totalTrades': len(self.trades),
                'active': self.active,
                'isPastDemo': self.is_past_demo,
                'period': getattr(self, 'past_period', 0)
            }
    
    def update_price(self, symbol, price):
        with self.lock:
            if symbol in self.positions and self.positions[symbol].get('active', False):
                pos = self.positions[symbol]
                pos['current_price'] = price
                if pos['isLong']:
                    pnl = (price - pos['entry']) / pos['entry'] * 100
                else:
                    pnl = (pos['entry'] - price) / pos['entry'] * 100
                pos['pnl'] = pnl
                
                if pos['isLong']:
                    if price <= pos.get('sl', 0) or price >= pos.get('tp', float('inf')):
                        self._close_position(symbol, price)
                else:
                    if price >= pos.get('sl', float('inf')) or price <= pos.get('tp', 0):
                        self._close_position(symbol, price)
                
                memory_store.set('demo_status', self.get_status(), 3600)
    
    def _close_position(self, symbol, price):
        if symbol not in self.positions:
            return None
        
        pos = self.positions[symbol]
        if not pos.get('active', False):
            return None
        
        pos['active'] = False
        pos['closeTime'] = datetime.now().isoformat()
        pos['exitPrice'] = price
        
        if pos['isLong']:
            pnl_percent = (price - pos['entry']) / pos['entry'] * 100
        else:
            pnl_percent = (pos['entry'] - price) / pos['entry'] * 100
        
        pnl_amount = pos['size'] * (price - pos['entry']) * (1 if pos['isLong'] else -1)
        pos['pnl'] = pnl_percent
        pos['pnlAmount'] = pnl_amount
        
        self.balance += pnl_amount
        self.trades.append(pos.copy())
        
        del self.positions[symbol]
        memory_store.set('demo_status', self.get_status(), 3600)
        return pos
    
    def open_position(self, symbol, entry, sl, tp, isLong, confidence):
        with self.lock:
            if not self.active:
                return None
            
            if symbol in self.positions and self.positions[symbol].get('active', False):
                return None
            
            risk_amount = self.balance * 0.02
            risk_per_unit = abs(entry - sl)
            if risk_per_unit == 0:
                return None
            
            position_size = risk_amount / (risk_per_unit * (1 + 0.001))
            position_size = min(position_size, self.balance * 0.5)
            
            self.positions[symbol] = {
                'entry': entry,
                'sl': sl,
                'tp': tp,
                'isLong': isLong,
                'active': True,
                'size': position_size,
                'current_price': entry,
                'pnl': 0,
                'confidence': confidence,
                'openTime': datetime.now().isoformat()
            }
            
            memory_store.set('demo_status', self.get_status(), 3600)
            return self.positions[symbol]

demo_trading = DemoTrading()

# ==================== توابع کمکی ====================
def fetch_url(url, timeout=TIMEOUT):
    try:
        req = urllib.request.Request(url, headers={
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36',
            'Accept': 'application/json'
        })
        with urllib.request.urlopen(req, timeout=timeout) as response:
            return json.loads(response.read().decode('utf-8'))
    except Exception as e:
        print(f"⚠️ خطا در دریافت {url}: {e}")
        return None

def format_symbol(symbol, exchange_name):
    if exchange_name in ['OKX', 'KuCoin']:
        return symbol.replace('USDT', '-USDT')
    return symbol

def parse_klines(exchange_name, data):
    candles = []
    try:
        if not data:
            return []
        if exchange_name == 'Binance':
            for d in data:
                if len(d) >= 6:
                    candles.append({'time': int(d[0]/1000), 'open': float(d[1]), 'high': float(d[2]), 'low': float(d[3]), 'close': float(d[4]), 'volume': float(d[5])})
        elif exchange_name == 'Bybit':
            if data and 'result' in data and 'list' in data['result']:
                for d in reversed(data['result']['list']):
                    if len(d) >= 6:
                        candles.append({'time': int(int(d[0])/1000), 'open': float(d[1]), 'high': float(d[2]), 'low': float(d[3]), 'close': float(d[4]), 'volume': float(d[5])})
        elif exchange_name == 'OKX':
            if data and 'data' in data:
                for d in data['data']:
                    if len(d) >= 6:
                        candles.append({'time': int(int(d[0])/1000), 'open': float(d[1]), 'high': float(d[2]), 'low': float(d[3]), 'close': float(d[4]), 'volume': float(d[5])})
        elif exchange_name == 'KuCoin':
            if data and 'data' in data:
                for d in data['data']:
                    if len(d) >= 6:
                        candles.append({'time': int(int(d[0])/1000), 'open': float(d[1]), 'close': float(d[2]), 'high': float(d[3]), 'low': float(d[4]), 'volume': float(d[5])})
    except Exception as e:
        print(f"⚠️ خطا در parse_klines: {e}")
        return []
    return sorted(candles, key=lambda x: x['time'])

def generate_demo_data(symbol="BTCUSDT", timeframe="15m", limit=200):
    candles = []
    base_price = 50000 if symbol == "BTCUSDT" else 3000 if symbol == "ETHUSDT" else 100
    
    if symbol == "BTCUSDT":
        base_price = 50000 + random.randint(-1000, 1000)
    elif symbol == "ETHUSDT":
        base_price = 3000 + random.randint(-100, 100)
    elif symbol == "BNBUSDT":
        base_price = 600 + random.randint(-20, 20)
    elif symbol == "XRPUSDT":
        base_price = 0.5 + random.randint(-5, 5) / 10
    elif symbol == "ADAUSDT":
        base_price = 0.4 + random.randint(-5, 5) / 10
    elif symbol == "SOLUSDT":
        base_price = 150 + random.randint(-10, 10)
    elif symbol == "DOTUSDT":
        base_price = 5 + random.randint(-1, 1)
    elif symbol == "DOGEUSDT":
        base_price = 0.1 + random.randint(-2, 2) / 100
    elif symbol == "AVAXUSDT":
        base_price = 30 + random.randint(-3, 3)
    elif symbol == "MATICUSDT":
        base_price = 0.7 + random.randint(-5, 5) / 10
    
    if timeframe in ['1m', '5m']:
        step = 60 if timeframe == '1m' else 300
    elif timeframe in ['15m', '30m']:
        step = 900 if timeframe == '15m' else 1800
    elif timeframe in ['1h', '4h']:
        step = 3600 if timeframe == '1h' else 14400
    else:
        step = 86400
    
    now = int(time.time())
    
    for i in range(limit):
        t = now - (limit - i) * step
        change = (random.random() - 0.5) * 0.02
        base_price = base_price * (1 + change)
        high = base_price * (1 + random.random() * 0.01)
        low = base_price * (1 - random.random() * 0.01)
        open_price = base_price * (1 + (random.random() - 0.5) * 0.005)
        close = base_price * (1 + (random.random() - 0.5) * 0.005)
        volume = random.randint(100, 10000)
        
        candles.append({
            'time': t,
            'open': open_price,
            'high': max(high, open_price, close),
            'low': min(low, open_price, close),
            'close': close,
            'volume': volume
        })
    
    return candles

def get_candles_from_exchange(exchange_name, symbol="BTCUSDT", timeframe="5m", limit=300):
    try:
        ex = next((e for e in TOP_EXCHANGES if e['name'] == exchange_name), None)
        if not ex:
            return None
        
        formatted = format_symbol(symbol, ex['name'])
        tf = ex['timeframes'].get(timeframe, '5m')
        url = f"{ex['base_url']}{ex['klines_url']}".format(formatted, tf, limit)
        data = fetch_url(url, timeout=TIMEOUT)
        if data:
            candles = parse_klines(ex['name'], data)
            if candles and len(candles) > 10:
                return {'success': True, 'exchange': ex['name'], 'symbol': symbol, 'timeframe': timeframe, 'data': candles, 'count': len(candles)}
    except Exception as e:
        print(f"⚠️ خطا در {exchange_name}: {e}")
    return None

def get_candles(symbol="BTCUSDT", timeframe="5m", limit=300, exchange=None):
    if exchange:
        result = get_candles_from_exchange(exchange, symbol, timeframe, limit)
        if result and result['success']:
            return result
    
    for ex in TOP_EXCHANGES:
        if ex['name'] == exchange:
            continue
        result = get_candles_from_exchange(ex['name'], symbol, timeframe, limit)
        if result and result['success']:
            return result
    
    print(f"⚠️ هیچ صرافی در دسترس نیست. استفاده از داده دمو برای {symbol}")
    demo_data = generate_demo_data(symbol, timeframe, limit)
    return {
        'success': True,
        'exchange': 'DEMO',
        'symbol': symbol,
        'timeframe': timeframe,
        'data': demo_data,
        'count': len(demo_data),
        'isDemo': True
    }

# ==================== INDICATORS ====================
def calcSMA(data, period):
    if not data or len(data) < period:
        return []
    r = []
    for i in range(len(data)):
        if i < period - 1:
            continue
        try:
            s = 0
            for j in range(i - period + 1, i + 1):
                if 'close' in data[j]:
                    s += data[j]['close']
            r.append({'time': data[i]['time'], 'value': s / period})
        except:
            continue
    return r

def calcEMA(data, period):
    if not data or len(data) == 0:
        return []
    r = []
    try:
        if 'close' not in data[0]:
            return []
        r.append({'time': data[0]['time'], 'value': data[0]['close']})
        k = 2 / (period + 1)
        for i in range(1, len(data)):
            if 'close' not in data[i]:
                continue
            ema = (data[i]['close'] - r[-1]['value']) * k + r[-1]['value']
            r.append({'time': data[i]['time'], 'value': ema})
    except:
        return []
    return r

def calcATR(data, period):
    if not data or len(data) < 2:
        return []
    r = []
    try:
        for i in range(len(data)):
            if i == 0:
                if 'high' in data[i] and 'low' in data[i]:
                    r.append({'time': data[i]['time'], 'value': data[i]['high'] - data[i]['low']})
                continue
            if 'high' not in data[i] or 'low' not in data[i] or 'close' not in data[i-1]:
                continue
            tr1 = data[i]['high'] - data[i]['low']
            tr2 = abs(data[i]['high'] - data[i-1]['close'])
            tr3 = abs(data[i]['low'] - data[i-1]['close'])
            tr = max(tr1, tr2, tr3)
            if i < period:
                r.append({'time': data[i]['time'], 'value': tr})
            else:
                r.append({'time': data[i]['time'], 'value': (r[-1]['value'] * (period - 1) + tr) / period})
    except:
        return []
    return r

def calcRSI(data, period):
    if not data or len(data) < period + 1:
        return []
    r = []
    try:
        gains, losses = 0, 0
        for i in range(1, period + 1):
            if 'close' not in data[i] or 'close' not in data[i-1]:
                return []
            change = data[i]['close'] - data[i-1]['close']
            if change > 0:
                gains += change
            else:
                losses += abs(change)
        avg_gain, avg_loss = gains / period, losses / period
        for i in range(period, len(data)):
            if 'close' not in data[i] or 'close' not in data[i-1]:
                continue
            if i == period:
                rs = avg_gain / (avg_loss if avg_loss > 0 else 0.001)
                rsi = 100 - (100 / (1 + rs))
            else:
                change = data[i]['close'] - data[i-1]['close']
                if change > 0:
                    avg_gain = (avg_gain * (period - 1) + change) / period
                    avg_loss = (avg_loss * (period - 1)) / period
                else:
                    avg_gain = (avg_gain * (period - 1)) / period
                    avg_loss = (avg_loss * (period - 1) + abs(change)) / period
                rs = avg_gain / (avg_loss if avg_loss > 0 else 0.001)
                rsi = 100 - (100 / (1 + rs))
            r.append({'time': data[i]['time'], 'value': rsi})
    except:
        return []
    return r

def calcMACD(data, fast=12, slow=26, signal=9):
    if not data or len(data) < slow:
        return {'macd': [], 'signal': [], 'histogram': []}
    ema_fast = calcEMA(data, fast)
    ema_slow = calcEMA(data, slow)
    if not ema_fast or not ema_slow:
        return {'macd': [], 'signal': [], 'histogram': []}
    macd_line = []
    for i in range(min(len(ema_fast), len(ema_slow))):
        macd_line.append({'time': ema_fast[i]['time'], 'value': ema_fast[i]['value'] - ema_slow[i]['value']})
    if not macd_line:
        return {'macd': [], 'signal': [], 'histogram': []}
    signal_line = calcEMA(macd_line, signal)
    if not signal_line:
        return {'macd': macd_line, 'signal': [], 'histogram': []}
    histogram = []
    for i in range(min(len(macd_line), len(signal_line))):
        histogram.append({'time': macd_line[i]['time'], 'value': macd_line[i]['value'] - signal_line[i]['value']})
    return {'macd': macd_line, 'signal': signal_line, 'histogram': histogram}

def calcBB(data, period, std_dev):
    if not data or len(data) < period:
        return {'upper': [], 'lower': [], 'mid': []}
    sma = calcSMA(data, period)
    if not sma:
        return {'upper': [], 'lower': [], 'mid': []}
    upper, lower, middle = [], [], []
    try:
        for i in range(len(data)):
            if i < period - 1:
                continue
            s = 0
            for j in range(i - period + 1, i + 1):
                if 'close' not in data[j]:
                    continue
                s += (data[j]['close'] - sma[i - period + 1]['value']) ** 2
            sd = math.sqrt(s / period)
            upper.append({'time': data[i]['time'], 'value': sma[i - period + 1]['value'] + std_dev * sd})
            lower.append({'time': data[i]['time'], 'value': sma[i - period + 1]['value'] - std_dev * sd})
            middle.append({'time': data[i]['time'], 'value': sma[i - period + 1]['value']})
    except:
        return {'upper': [], 'lower': [], 'mid': []}
    return {'upper': upper, 'lower': lower, 'mid': middle}

def calcVWAP(data):
    if not data:
        return []
    r, cum_volume, cum_tp_volume = [], 0, 0
    try:
        for i in range(len(data)):
            if 'high' not in data[i] or 'low' not in data[i] or 'close' not in data[i] or 'volume' not in data[i]:
                continue
            tp = (data[i]['high'] + data[i]['low'] + data[i]['close']) / 3
            cum_tp_volume += tp * data[i]['volume']
            cum_volume += data[i]['volume']
            r.append({'time': data[i]['time'], 'value': cum_tp_volume / cum_volume if cum_volume > 0 else data[i]['close']})
    except:
        return []
    return r

def calcSuperTrend(data, period=10, multiplier=3):
    if not data or len(data) < period:
        return {'line': [], 'upper': [], 'lower': [], 'trend': 1}
    atr = calcATR(data, period)
    if not atr:
        return {'line': [], 'upper': [], 'lower': [], 'trend': 1}
    upper, lower, trend = [], [], []
    prev_trend = 1
    try:
        for i in range(len(data)):
            if i < period:
                upper.append({'time': data[i]['time'], 'value': data[i]['high']})
                lower.append({'time': data[i]['time'], 'value': data[i]['low']})
                trend.append({'time': data[i]['time'], 'value': data[i]['close']})
                continue
            atr_val = atr[i]['value'] if i < len(atr) else 1
            hl2 = (data[i]['high'] + data[i]['low']) / 2
            basic_upper, basic_lower = hl2 + multiplier * atr_val, hl2 - multiplier * atr_val
            if i > 0:
                final_upper = basic_upper if (basic_upper < upper[-1]['value'] or data[i-1]['close'] > upper[-1]['value']) else upper[-1]['value']
                final_lower = basic_lower if (basic_lower > lower[-1]['value'] or data[i-1]['close'] < lower[-1]['value']) else lower[-1]['value']
            else:
                final_upper, final_lower = basic_upper, basic_lower
            upper.append({'time': data[i]['time'], 'value': final_upper})
            lower.append({'time': data[i]['time'], 'value': final_lower})
            current_trend = 1 if data[i]['close'] > final_upper else (-1 if data[i]['close'] < final_lower else prev_trend)
            trend.append({'time': data[i]['time'], 'value': final_lower if current_trend == 1 else final_upper})
            prev_trend = current_trend
    except:
        return {'line': [], 'upper': [], 'lower': [], 'trend': 1}
    return {'line': trend, 'upper': upper, 'lower': lower, 'trend': prev_trend}

def calcDonchian(data, period=20):
    if not data or len(data) < period:
        return {'upper': [], 'lower': [], 'mid': []}
    upper, lower, mid = [], [], []
    try:
        for i in range(len(data)):
            if i < period - 1:
                upper.append({'time': data[i]['time'], 'value': None})
                lower.append({'time': data[i]['time'], 'value': None})
                mid.append({'time': data[i]['time'], 'value': None})
                continue
            high, low = data[i]['high'], data[i]['low']
            for j in range(i - period + 1, i + 1):
                if data[j]['high'] > high:
                    high = data[j]['high']
                if data[j]['low'] < low:
                    low = data[j]['low']
            upper.append({'time': data[i]['time'], 'value': high})
            lower.append({'time': data[i]['time'], 'value': low})
            mid.append({'time': data[i]['time'], 'value': (high + low) / 2})
    except:
        return {'upper': [], 'lower': [], 'mid': []}
    return {'upper': upper, 'lower': lower, 'mid': mid}

# ==================== AI SIGNAL ENGINE ====================
def analyze_signal(data):
    if not data or len(data) < 60:
        return None
    try:
        last = data[-1]
        if 'close' not in last:
            return None
        
        rsi = calcRSI(data, 14)
        rsi_val = rsi[-1]['value'] if rsi else 50
        
        macd = calcMACD(data, 12, 26, 9)
        macd_val = macd['macd'][-1]['value'] if macd['macd'] else 0
        sig_val = macd['signal'][-1]['value'] if macd['signal'] else 0
        hist_val = macd['histogram'][-1]['value'] if macd['histogram'] else 0
        
        bb = calcBB(data, 20, 2)
        bb_u = bb['upper'][-1]['value'] if bb['upper'] else last.get('high', last['close'])
        bb_l = bb['lower'][-1]['value'] if bb['lower'] else last.get('low', last['close'])
        bb_pos = (last['close'] - bb_l) / (bb_u - bb_l) if (bb_u - bb_l) > 0 else 0.5
        
        ema20 = calcEMA(data, 20)
        ema50 = calcEMA(data, 50)
        ema200 = calcEMA(data, 200)
        e20 = ema20[-1]['value'] if ema20 else last['close']
        e50 = ema50[-1]['value'] if ema50 else last['close']
        e200 = ema200[-1]['value'] if ema200 else last['close']
        
        atr = calcATR(data, 14)
        atr_val = atr[-1]['value'] if atr else (last.get('high', last['close']) - last.get('low', last['close']))
        
        vwap = calcVWAP(data)
        vwap_val = vwap[-1]['value'] if vwap else last['close']
        
        avg_vol = sum(d.get('volume', 0) for d in data[-20:]) / 20
        vol_ratio = last.get('volume', 0) / (avg_vol if avg_vol > 0 else 1)
        
        long_score, short_score = 0, 0
        total_possible = 45
        
        if rsi_val < 20:
            long_score += 4
        elif rsi_val < 30:
            long_score += 3
        elif rsi_val < 40:
            long_score += 1.5
        elif rsi_val > 80:
            short_score += 4
        elif rsi_val > 70:
            short_score += 3
        elif rsi_val > 60:
            short_score += 1.5
        
        if hist_val > 0 and macd_val > sig_val:
            long_score += 2.5
        elif hist_val < 0 and macd_val < sig_val:
            short_score += 2.5
        
        if bb_pos < 0.1:
            long_score += 3
        elif bb_pos < 0.25:
            long_score += 2
        elif bb_pos > 0.9:
            short_score += 3
        elif bb_pos > 0.75:
            short_score += 2
        
        if last['close'] > e20 and e20 > e50 and e50 > e200:
            long_score += 3
        elif last['close'] < e20 and e20 < e50 and e50 < e200:
            short_score += 3
        
        if vol_ratio > 2 and last['close'] > last.get('open', last['close']):
            long_score += 2.5
        elif vol_ratio > 2 and last['close'] < last.get('open', last['close']):
            short_score += 2.5
        
        if last['close'] > vwap_val:
            long_score += 1
        else:
            short_score += 1
        
        long_pct = min(100, (long_score / total_possible) * 100)
        short_pct = min(100, (short_score / total_possible) * 100)
        
        if long_pct >= 60 and long_pct > short_pct + 15:
            signal, signal_class, confidence = 'STRONG LONG', 'long', min(100, round(long_pct))
        elif long_pct >= 50 and long_pct > short_pct:
            signal, signal_class, confidence = 'LONG', 'long', min(100, round(long_pct))
        elif short_pct >= 60 and short_pct > long_pct + 15:
            signal, signal_class, confidence = 'STRONG SHORT', 'short', min(100, round(short_pct))
        elif short_pct >= 50 and short_pct > long_pct:
            signal, signal_class, confidence = 'SHORT', 'short', min(100, round(short_pct))
        else:
            signal, signal_class, confidence = 'NEUTRAL', 'neutral', min(100, round(max(long_pct, short_pct)))
        
        entry = last['close'] * (1 + SLIPPAGE if signal_class == 'short' else 1 - SLIPPAGE)
        
        if signal_class == 'long':
            sl = min(last.get('low', last['close']), bb_l) * (1 - SLIPPAGE)
            risk = entry - sl
            tp1, tp2, tp3 = entry + risk * 1.5, entry + risk * 2.5, entry + risk * 4
        elif signal_class == 'short':
            sl = max(last.get('high', last['close']), bb_u) * (1 + SLIPPAGE)
            risk = sl - entry
            tp1, tp2, tp3 = entry - risk * 1.5, entry - risk * 2.5, entry - risk * 4
        else:
            entry, sl = last['close'], entry - atr_val * 2.5
            tp1, tp2, tp3 = entry + atr_val * 2.5, entry + atr_val * 4, entry + atr_val * 6
        
        return {
            'signal': signal, 'confidence': confidence, 'signalClass': signal_class,
            'entry': entry, 'sl': sl, 'tp1': tp1, 'tp2': tp2, 'tp3': tp3
        }
    except Exception as e:
        print(f"⚠️ خطا در analyze_signal: {e}")
        return None

# ==================== STRATEGIES ====================
def strategy_combined(data):
    analysis = analyze_signal(data)
    if not analysis or 'STRONG' not in analysis['signal']:
        return None
    return {'is_long': 'LONG' in analysis['signal'], 'entry': analysis['entry'], 'sl': analysis['sl'], 'tp': analysis['tp2'], 'confidence': analysis['confidence']}

def strategy_multi(data):
    analysis = analyze_signal(data)
    if not analysis or analysis['signal'] == 'NEUTRAL':
        return None
    return {'is_long': 'LONG' in analysis['signal'], 'entry': analysis['entry'], 'sl': analysis['sl'], 'tp': analysis['tp2'], 'confidence': analysis['confidence']}

def strategy_trend(data):
    if not data:
        return None
    current = data[-1]
    ema20, ema50, ema200 = calcEMA(data, 20), calcEMA(data, 50), calcEMA(data, 200)
    if not ema20 or not ema50 or not ema200:
        return None
    e20, e50, e200 = ema20[-1]['value'], ema50[-1]['value'], ema200[-1]['value']
    atr = calcATR(data, 14)
    atr_val = atr[-1]['value'] if atr else (current.get('high', current['close']) - current.get('low', current['close']))
    is_long = current['close'] > e20 and e20 > e50 and e50 > e200
    is_short = current['close'] < e20 and e20 < e50 and e50 < e200
    if not is_long and not is_short:
        return None
    entry = current['close']
    sl = entry - atr_val * 2.5 if is_long else entry + atr_val * 2.5
    tp = entry + abs(entry - sl) * 3 if is_long else entry - abs(entry - sl) * 3
    return {'is_long': is_long, 'entry': entry, 'sl': sl, 'tp': tp, 'confidence': 75}

def strategy_mean(data):
    if not data:
        return None
    current = data[-1]
    rsi = calcRSI(data, 14)
    rsi_val = rsi[-1]['value'] if rsi else 50
    bb = calcBB(data, 20, 2)
    bb_l = bb['lower'][-1]['value'] if bb['lower'] else current.get('low', current['close'])
    bb_u = bb['upper'][-1]['value'] if bb['upper'] else current.get('high', current['close'])
    atr = calcATR(data, 14)
    atr_val = atr[-1]['value'] if atr else (current.get('high', current['close']) - current.get('low', current['close']))
    is_long = rsi_val < 25 and current['close'] < bb_l
    is_short = rsi_val > 75 and current['close'] > bb_u
    if not is_long and not is_short:
        return None
    entry = current['close']
    sl = entry - atr_val * 1.5 if is_long else entry + atr_val * 1.5
    tp = bb_l + (current['close'] - bb_l) * 1.5 if is_long else bb_u - (bb_u - current['close']) * 1.5
    return {'is_long': is_long, 'entry': entry, 'sl': sl, 'tp': tp, 'confidence': 70}

def strategy_breakout(data):
    if not data:
        return None
    current = data[-1]
    donchian = calcDonchian(data, 20)
    upper = donchian['upper'][-1]['value'] if donchian['upper'] else current.get('high', current['close'])
    lower = donchian['lower'][-1]['value'] if donchian['lower'] else current.get('low', current['close'])
    atr = calcATR(data, 14)
    atr_val = atr[-1]['value'] if atr else (current.get('high', current['close']) - current.get('low', current['close']))
    avg_vol = sum(d.get('volume', 0) for d in data[-20:]) / 20
    vol_ratio = current.get('volume', 0) / (avg_vol if avg_vol > 0 else 1)
    is_long = current['close'] > upper * 1.002 and vol_ratio > 1.5
    is_short = current['close'] < lower * 0.998 and vol_ratio > 1.5
    if not is_long and not is_short:
        return None
    entry = current['close']
    sl = entry - atr_val * 2 if is_long else entry + atr_val * 2
    tp = entry + abs(entry - sl) * 3.5 if is_long else entry - abs(entry - sl) * 3.5
    return {'is_long': is_long, 'entry': entry, 'sl': sl, 'tp': tp, 'confidence': 72}

def strategy_smart(data):
    if not data:
        return None
    analysis = analyze_signal(data)
    if not analysis:
        return None
    current = data[-1]
    ema20, ema50 = calcEMA(data, 20), calcEMA(data, 50)
    e20 = ema20[-1]['value'] if ema20 else current['close']
    e50 = ema50[-1]['value'] if ema50 else current['close']
    super_trend = calcSuperTrend(data, 10, 3)
    st_trend = super_trend['trend'] if super_trend else 1
    is_long = ('LONG' in analysis['signal'] and current['close'] > e20 and e20 > e50 and st_trend == 1) or ('STRONG LONG' in analysis['signal'] and current['close'] > e50)
    is_short = ('SHORT' in analysis['signal'] and current['close'] < e20 and e20 < e50 and st_trend == -1) or ('STRONG SHORT' in analysis['signal'] and current['close'] < e50)
    if not is_long and not is_short:
        return None
    return {'is_long': is_long, 'entry': analysis['entry'], 'sl': analysis['sl'], 'tp': analysis['tp3'], 'confidence': analysis['confidence']}

# ==================== ULTIMATE HYBRID STRATEGY ====================
def strategy_ultimate_hybrid(data):
    if not data or len(data) < 60:
        return None
    
    results = {}
    strategy_funcs = {
        'combined': strategy_combined,
        'multi': strategy_multi,
        'trend': strategy_trend,
        'mean': strategy_mean,
        'breakout': strategy_breakout,
        'smart': strategy_smart
    }
    
    for name, func in strategy_funcs.items():
        try:
            result = func(data)
            if result:
                results[name] = result
        except:
            continue
    
    if not results:
        return None
    
    long_votes, short_votes = 0, 0
    best_entry, best_sl, best_tp = None, None, None
    best_confidence = 0
    
    for name, result in results.items():
        weight = STRATEGY_WEIGHTS.get(name, 1.0)
        confidence = result.get('confidence', 50)
        
        if result['is_long']:
            long_votes += weight * (confidence / 100)
        else:
            short_votes += weight * (confidence / 100)
        
        if confidence > best_confidence:
            best_confidence = confidence
            best_entry = result['entry']
            best_sl = result['sl']
            best_tp = result['tp']
    
    if not best_entry:
        return None
    
    is_long = long_votes > short_votes
    final_confidence = min(100, max(50, round((max(long_votes, short_votes) / sum(STRATEGY_WEIGHTS.values()) * 100) + 20)))
    
    return {
        'is_long': is_long,
        'entry': best_entry,
        'sl': best_sl,
        'tp': best_tp,
        'confidence': final_confidence,
        'strategies': len(results)
    }

# ==================== BACKTEST ENGINE ====================
def run_backtest(data, initial_capital, risk_per_trade, max_trades):
    if not data or len(data) < 100:
        return {
            'total': 0, 'wins': 0, 'losses': 0, 'winRate': 0,
            'totalPnL': 0, 'maxProfit': 0, 'maxLoss': 0,
            'finalBalance': initial_capital, 'roi': 0,
            'equityCurve': [{'time': data[0]['time'] if data else 0, 'balance': initial_capital}],
            'trades': []
        }
    
    trades = []
    wins, losses = 0, 0
    total_pnl, gross_profit, gross_loss = 0, 0, 0
    max_profit, max_loss = 0, 0
    current_balance = initial_capital
    equity_curve = [{'time': data[0]['time'], 'balance': initial_capital}]
    consecutive_losses = 0
    total_trades = 0
    
    for i in range(100, len(data) - 15):
        if total_trades >= max_trades:
            break
        
        slice_data = data[:i+1]
        current = data[i]
        future = data[i+1:i+16]
        
        if not future:
            break
        
        try:
            result = strategy_ultimate_hybrid(slice_data)
            if not result:
                continue
            
            is_long = result['is_long']
            entry = result['entry']
            sl = result['sl']
            tp = result['tp']
            
            if entry is None or sl is None or tp is None:
                continue
            
            if consecutive_losses >= 4:
                adjusted_risk = risk_per_trade * 0.3
            elif consecutive_losses >= 3:
                adjusted_risk = risk_per_trade * 0.5
            elif consecutive_losses >= 2:
                adjusted_risk = risk_per_trade * 0.7
            else:
                adjusted_risk = risk_per_trade
            
            risk_amount = current_balance * adjusted_risk
            risk_per_unit = abs(entry - sl)
            if risk_per_unit == 0:
                continue
            position_size = risk_amount / (risk_per_unit * (1 + SLIPPAGE))
            
            hit_tp, hit_sl = False, False
            exit_price, exit_time = entry, current['time']
            
            for j, f in enumerate(future):
                if is_long:
                    if f['low'] <= sl * (1 - SLIPPAGE):
                        hit_sl = True
                        exit_price = sl * (1 - SLIPPAGE)
                        exit_time = f['time']
                        break
                    if f['high'] >= tp * (1 + SLIPPAGE):
                        hit_tp = True
                        exit_price = tp * (1 + SLIPPAGE)
                        exit_time = f['time']
                        break
                else:
                    if f['high'] >= sl * (1 + SLIPPAGE):
                        hit_sl = True
                        exit_price = sl * (1 + SLIPPAGE)
                        exit_time = f['time']
                        break
                    if f['low'] <= tp * (1 - SLIPPAGE):
                        hit_tp = True
                        exit_price = tp * (1 - SLIPPAGE)
                        exit_time = f['time']
                        break
                exit_time = f['time']
            
            if not hit_tp and not hit_sl:
                exit_price = future[-1]['close']
                exit_time = future[-1]['time']
            
            if is_long:
                pnl_percent = ((exit_price - entry) / entry - COMMISSION) * 100
            else:
                pnl_percent = ((entry - exit_price) / entry - COMMISSION) * 100
            
            trade_pnl = position_size * (exit_price - entry) * (1 if is_long else -1)
            pnl_percent_of_balance = (trade_pnl / current_balance) * 100 if current_balance > 0 else 0
            
            if pnl_percent > 0:
                wins += 1
                consecutive_losses = 0
                gross_profit += pnl_percent_of_balance
            else:
                losses += 1
                consecutive_losses += 1
                gross_loss += abs(pnl_percent_of_balance)
            
            current_balance += trade_pnl
            total_pnl += pnl_percent_of_balance
            
            if pnl_percent > max_profit:
                max_profit = pnl_percent
            if pnl_percent < max_loss:
                max_loss = pnl_percent
            
            equity_curve.append({'time': exit_time, 'balance': current_balance})
            trades.append({
                'entryTime': current['time'],
                'exitTime': exit_time,
                'entry': entry,
                'exitPrice': exit_price,
                'tp': tp,
                'sl': sl,
                'isLong': is_long,
                'pnl': pnl_percent,
                'hitTP': hit_tp,
                'hitSL': hit_sl,
                'balance': current_balance,
                'positionSize': position_size
            })
            total_trades += 1
            
        except Exception as e:
            print(f"⚠️ خطا در اجرای معامله: {e}")
            continue
    
    total = len(trades)
    win_rate = round((wins / total) * 100) if total > 0 else 0
    roi = ((current_balance - initial_capital) / initial_capital) * 100 if initial_capital > 0 else 0
    
    return {
        'total': total,
        'wins': wins,
        'losses': losses,
        'winRate': win_rate,
        'totalPnL': total_pnl,
        'maxProfit': max_profit,
        'maxLoss': max_loss,
        'finalBalance': current_balance,
        'roi': roi,
        'equityCurve': equity_curve,
        'trades': trades
    }

# ==================== PAST DEMO ENGINE ====================
def run_past_demo(symbols, timeframes, initial_capital, period_months, exchange='Binance'):
    results = {}
    all_trades = []
    total_wins, total_losses = 0, 0
    total_pnl = 0
    final_balance = initial_capital
    equity_curve = [{'time': int(time.time()), 'balance': initial_capital}]
    
    if period_months == 1:
        limit = 200
    elif period_months == 2:
        limit = 400
    elif period_months == 3:
        limit = 600
    elif period_months == 6:
        limit = 1000
    else:
        limit = 1500
    
    for symbol in symbols:
        current_balance = initial_capital / len(symbols)
        
        for tf in timeframes:
            try:
                data_result = get_candles(symbol, tf, limit, exchange)
                if not data_result['success'] or len(data_result['data']) < 100:
                    continue
                
                data = data_result['data']
                result = run_backtest(data, current_balance, 0.02, 20)
                
                if result['total'] > 0:
                    all_trades.extend(result['trades'])
                    total_wins += result['wins']
                    total_losses += result['losses']
                    total_pnl += result['totalPnL']
                    final_balance += result['finalBalance'] - (initial_capital / len(symbols))
                    
                    for e in result['equityCurve']:
                        equity_curve.append({'time': e['time'], 'balance': final_balance})
                    
                    results[f"{symbol}_{tf}"] = {
                        'total': result['total'],
                        'wins': result['wins'],
                        'losses': result['losses'],
                        'winRate': result['winRate'],
                        'totalPnL': result['totalPnL'],
                        'finalBalance': result['finalBalance'],
                        'roi': result['roi']
                    }
            except Exception as e:
                print(f"⚠️ خطا در {symbol} {tf}: {e}")
                continue
    
    total_trades = len(all_trades)
    win_rate = round((total_wins / total_trades) * 100) if total_trades > 0 else 0
    roi = ((final_balance - initial_capital) / initial_capital) * 100 if initial_capital > 0 else 0
    
    return {
        'success': True,
        'totalTrades': total_trades,
        'wins': total_wins,
        'losses': total_losses,
        'winRate': win_rate,
        'totalPnL': total_pnl,
        'finalBalance': final_balance,
        'roi': roi,
        'equityCurve': equity_curve,
        'trades': all_trades,
        'details': results,
        'period': period_months,
        'symbols': symbols,
        'timeframes': timeframes
    }

# ==================== FLASK API ====================
@app.route("/")
def index():
    return HTML_PAGE

@app.route("/api/candles")
def api_candles():
    try:
        symbol = request.args.get('symbol', 'BTCUSDT')
        timeframe = request.args.get('timeframe', '15m')
        limit = int(request.args.get('limit', 200))
        exchange = request.args.get('exchange', None)
        result = get_candles(symbol, timeframe, limit, exchange)
        return jsonify(result)
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)})

@app.route("/api/combined")
def api_combined():
    try:
        symbol = request.args.get('symbol', 'BTCUSDT')
        exchange = request.args.get('exchange', None)
        results = {}
        for tf in ALL_TIMEFRAMES:
            try:
                result = get_candles(symbol, tf, 200, exchange)
                if result['success']:
                    analysis = analyze_signal(result['data'])
                    if analysis:
                        result['analysis'] = analysis
                    results[tf] = result
                else:
                    results[tf] = {'success': False, 'error': 'No data'}
            except Exception as e:
                results[tf] = {'success': False, 'error': str(e)}
        return jsonify({'success': True, 'symbol': symbol, 'results': results})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)})

@app.route("/api/backtest")
def api_backtest():
    try:
        symbol = request.args.get('symbol', 'BTCUSDT')
        timeframe = request.args.get('timeframe', '1d')
        initial_capital = float(request.args.get('capital', 1000))
        risk = float(request.args.get('risk', 0.02))
        max_trades = int(request.args.get('maxTrades', 50))
        limit = int(request.args.get('limit', 600))
        exchange = request.args.get('exchange', None)
        
        result = get_candles(symbol, timeframe, limit, exchange)
        if not result['success'] or len(result['data']) < 100:
            return jsonify({'success': False, 'error': 'داده کافی نیست'})
        
        backtest_result = run_backtest(
            result['data'], initial_capital, risk, max_trades
        )
        
        return jsonify({'success': True, **backtest_result})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)})

@app.route("/api/pastdemo", methods=['POST'])
def api_pastdemo():
    try:
        data = request.get_json()
        period_months = int(data.get('period', 6))
        initial_capital = float(data.get('capital', 10000))
        exchange = data.get('exchange', 'Binance')
        timeframes = data.get('timeframes', ['1h', '4h', '1d'])
        symbols = data.get('symbols', TOP_10_SYMBOLS)
        
        result = run_past_demo(symbols, timeframes, initial_capital, period_months, exchange)
        return jsonify(result)
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)})

@app.route("/api/demo/start", methods=['POST'])
def demo_start():
    try:
        data = request.get_json()
        balance = float(data.get('balance', 10000))
        timeframes = data.get('timeframes', ['15m', '1h', '4h'])
        exchange = data.get('exchange', 'Binance')
        
        demo_trading.exchange = exchange
        result = demo_trading.start(balance, timeframes)
        
        return jsonify({'success': True, **result})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)})

@app.route("/api/demo/stop", methods=['POST'])
def demo_stop():
    try:
        result = demo_trading.stop()
        return jsonify({'success': True, **result})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)})

@app.route("/api/demo/status")
def demo_status():
    try:
        cached = memory_store.get('demo_status')
        if cached:
            return jsonify({'success': True, **cached})
        
        result = demo_trading.get_status()
        memory_store.set('demo_status', result, 3600)
        return jsonify({'success': True, **result})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)})

@app.route("/api/exchanges")
def api_exchanges():
    return jsonify({'success': True, 'exchanges': [e['name'] for e in TOP_EXCHANGES]})

@app.route("/api/status")
def api_status():
    return jsonify({
        "status": "online",
        "timestamp": datetime.now().isoformat(),
        "exchanges": len(TOP_EXCHANGES),
        "version": "v9.0"
    })

# ==================== HTML PAGE (کامل) ====================
HTML_PAGE = """
<!DOCTYPE html>
<html lang="fa" dir="rtl">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>🧠 Brain Tunnel v9.0</title>
<script src="https://unpkg.com/lightweight-charts@4.2.2/dist/lightweight-charts.standalone.production.js"></script>
<style>
*{margin:0;padding:0;box-sizing:border-box}
body{font-family:'Segoe UI',Tahoma,sans-serif;background:#050810;color:#e0e0e0;min-height:100vh}
.header{background:linear-gradient(135deg,#0a1520,#081220);border-bottom:2px solid #ff00ff;padding:6px 10px;display:flex;align-items:center;gap:6px;flex-wrap:wrap;min-height:44px}
.header h1{color:#ff88ff;font-size:13px}
.badge{background:rgba(255,0,255,0.15);color:#ff88ff;padding:2px 8px;border-radius:10px;font-size:8px;border:1px solid rgba(255,0,255,0.3)}
.btn-exchange{background:rgba(0,212,255,0.15);border:1px solid #00d4ff;color:#00d4ff;padding:2px 8px;border-radius:10px;font-size:8px;cursor:pointer}
.btn-exchange.active{background:#00d4ff;color:#000}
.btn-mode{background:rgba(255,0,255,0.2);border:1px solid #ff00ff;color:#ff88ff;padding:2px 10px;border-radius:10px;font-size:8px;cursor:pointer}
.btn-mode.active{background:#ff00ff;color:#000}
.controls{background:#0a1520;border-bottom:1px solid #1a2a3a;padding:4px 8px;display:flex;gap:4px;flex-wrap:wrap;align-items:center}
.controls select,.controls button{background:#1a2a3a;border:1px solid #2a4a5a;color:#e0e0e0;padding:4px 6px;border-radius:4px;font-size:10px;outline:none}
.controls button{cursor:pointer}
.controls button.active{background:#ff00ff;color:#0a0e17}
.tf-btn{padding:4px 5px!important;font-size:9px!important}
.tf-btn.ultimate{background:linear-gradient(135deg,#1a2a3a,#2a0a2a)!important;border-color:#ff00ff!important;color:#ff88ff!important}
.symbol-info{display:flex;gap:8px;align-items:center;padding:4px 10px;background:#050810;border-bottom:1px solid #1a2a3a;font-size:10px;overflow-x:auto}
.symbol-info .price{font-size:16px;font-weight:bold;font-family:monospace}
.symbol-info .price.up{color:#00c853}
.symbol-info .price.down{color:#ff1744}
.chart-wrapper{position:relative;width:100%;height:calc(100vh - 180px);min-height:300px;background:#050810}
.chart-container{display:flex;height:100%}
.chart-main{flex:1;position:relative;overflow:hidden}
#chartDiv{width:100%;height:100%}
.chart-panel{width:48px;background:#0a1520;border-left:1px solid #1a2a3a;display:flex;flex-direction:column;align-items:center;padding:3px 0;gap:2px;overflow-y:auto}
.chart-panel button{width:38px;min-height:28px;background:#1a2a3a;border:1px solid #2a4a5a;color:#8899aa;border-radius:4px;cursor:pointer;font-size:7px;display:flex;align-items:center;justify-content:center;text-align:center;padding:1px}
.chart-panel button.active{background:#ff00ff;color:#0a0e17}
.btn-live{background:linear-gradient(135deg,#1a2a3a,#0a2a2a)!important;border-color:#00d4ff!important;color:#00d4ff!important;min-height:36px!important}
.btn-live.active{background:linear-gradient(135deg,#00d4ff,#0088aa)!important;color:#000!important}
.btn-past{background:linear-gradient(135deg,#1a2a3a,#2a1a0a)!important;border-color:#ff8800!important;color:#ff8800!important;min-height:36px!important}
.btn-past.active{background:linear-gradient(135deg,#ff8800,#cc6600)!important;color:#000!important}
.loading{position:absolute;top:50%;left:50%;transform:translate(-50%,-50%);text-align:center;z-index:50}
.loading.hidden{display:none}
.spinner{width:32px;height:32px;border:3px solid #1a2a3a;border-top-color:#ff00ff;border-radius:50%;animation:spin 1s linear infinite;margin:0 auto 6px}
@keyframes spin{to{transform:rotate(360deg)}}
.loading p{color:#667788;font-size:10px}
.status-bar{background:#0a1520;border-top:1px solid #1a2a3a;padding:3px 10px;font-size:8px;color:#445566;display:flex;justify-content:space-between;flex-wrap:wrap}
.panel{display:none;position:relative;z-index:220;width:calc(100% - 12px);max-width:450px;margin:6px auto;background:rgba(5,8,16,0.98);border-radius:6px;padding:10px;font-size:10px}
.panel.show{display:block}
.panel h4{font-size:11px;text-align:center;border-bottom:1px solid;padding-bottom:4px}
.close-btn{position:absolute;top:4px;right:6px;background:none;border:none;color:#556677;cursor:pointer;font-size:12px}
.combined-panel{border:1px solid #ff00ff}
.combined-panel h4{color:#ff88ff}
.tf-signal-row{display:flex;justify-content:space-between;padding:3px 0;font-size:10px;border-bottom:1px solid rgba(26,42,58,0.5)}
.tf-signal.long{color:#00c853}
.tf-signal.short{color:#ff1744}
.tf-signal.neutral{color:#ffaa00}
.combined-summary{text-align:center;margin-top:8px;padding-top:8px;border-top:1px solid rgba(255,0,255,0.3)}
.final-signal{font-size:16px;font-weight:bold;padding:8px 16px;border-radius:6px;display:inline-block}
.final-signal.long{background:rgba(0,200,83,0.2);color:#00c853;border:2px solid #00c853}
.final-signal.short{background:rgba(255,23,68,0.2);color:#ff1744;border:2px solid #ff1744}
.final-signal.neutral{background:rgba(255,170,0,0.2);color:#ffaa00;border:2px solid #ffaa00}
.backtest-panel{border:2px solid #ff00ff}
.backtest-panel h4{color:#ff88ff}
.bt-row{display:flex;justify-content:space-between;padding:4px 0;font-size:10px}
.bt-input{background:#1a2a3a;border:1px solid #2a4a5a;color:#e0e0e0;padding:3px 6px;border-radius:3px;font-size:10px;min-width:100px}
.bt-run-btn{width:100%;margin-top:8px;background:linear-gradient(135deg,#ff00ff,#aa00aa);border:none;color:#fff;padding:8px;border-radius:5px;font-size:12px;font-weight:bold;cursor:pointer}
.bt-stat-row{display:flex;justify-content:space-between;padding:3px 0;font-size:10px;color:#667788}
.bt-stat-row .pos{color:#00c853}
.bt-stat-row .neg{color:#ff1744}
.bt-stat-row .info{color:#ff88ff}
.equity-chart-container{width:100%;height:140px;background:#0a0e17;border:1px solid #2a4a5a;border-radius:5px;margin-top:8px}
.equity-chart-container canvas{width:100%;height:100%}
.demo-panel{border:2px solid #00d4ff}
.demo-panel h4{color:#00d4ff}
.past-demo-panel{border:2px solid #ff8800}
.past-demo-panel h4{color:#ff8800}
.demo-row{display:flex;justify-content:space-between;padding:3px 0;font-size:10px;border-bottom:1px solid rgba(0,212,255,0.1)}
.demo-row .value.profit{color:#00c853}
.demo-row .value.loss{color:#ff1744}
.trade-item{padding:4px;margin:3px 0;background:rgba(26,42,58,0.3);border-radius:4px;font-size:9px}
.trade-item .symbol{color:#ff88ff}
.trade-item .pnl.profit{color:#00c853}
.trade-item .pnl.loss{color:#ff1744}
.btn-backtest{background:linear-gradient(135deg,#1a2a3a,#0a2a1a)!important;border-color:#00c853!important;color:#00c853!important;min-height:36px!important}
.btn-ai{background:linear-gradient(135deg,#1a2a3a,#2a0a2a)!important;border-color:#ff00ff!important;color:#ff88ff!important;min-height:36px!important}
@media(max-width:480px){.chart-wrapper{height:calc(100vh - 200px)}.chart-panel{width:42px}.chart-panel button{width:34px;min-height:24px;font-size:6px}}
</style>
</head>
<body>
<div class="header">
<h1>🧠 Brain Tunnel v9.0</h1>
<span class="badge">ULTIMATE</span>
<span class="badge" id="currentExchange">Binance</span>
<button class="btn-exchange active" onclick="selectExchange('Binance')">Binance</button>
<button class="btn-exchange" onclick="selectExchange('Bybit')">Bybit</button>
<button class="btn-exchange" onclick="selectExchange('OKX')">OKX</button>
<button class="btn-exchange" onclick="selectExchange('KuCoin')">KuCoin</button>
<button class="btn-mode active" onclick="toggleMode('demo')">📊 دمو</button>
<button class="btn-mode" onclick="toggleMode('real')">💰 واقعی</button>
</div>
<div class="controls">
<select id="symbolSelect"><option value="BTCUSDT">BTC</option><option value="ETHUSDT">ETH</option><option value="BNBUSDT">BNB</option><option value="XRPUSDT">XRP</option><option value="ADAUSDT">ADA</option><option value="SOLUSDT">SOL</option><option value="DOTUSDT">DOT</option><option value="DOGEUSDT">DOGE</option><option value="AVAXUSDT">AVAX</option><option value="MATICUSDT">MATIC</option></select>
<button class="tf-btn" data-tf="1m">1m</button><button class="tf-btn" data-tf="5m">5m</button><button class="tf-btn" data-tf="15m">15m</button><button class="tf-btn" data-tf="30m">30m</button><button class="tf-btn" data-tf="1h">1h</button><button class="tf-btn" data-tf="4h">4h</button><button class="tf-btn" data-tf="1d">1d</button><button class="tf-btn ultimate active" data-tf="ultimate">🚀 ULTIMATE</button>
<select id="limitSelect"><option value="100">100</option><option value="200" selected>200</option><option value="300">300</option><option value="500">500</option><option value="1000">1000</option></select>
<button onclick="loadChart()">🔄</button>
<button class="btn-live" id="btnLive" onclick="toggleLive()">▶ زنده</button>
<button class="btn-past" id="btnPast" onclick="togglePastDemo()">📜 گذشته</button>
</div>
<div class="symbol-info" id="symbolInfo">
<span class="price" id="mainPrice">—</span><span class="change" id="priceChange">—</span>
<span class="detail">H:<span id="highPrice">—</span></span><span class="detail">L:<span id="lowPrice">—</span></span><span class="detail">V:<span id="volumeInfo">—</span></span>
</div>
<div class="chart-wrapper">
<div class="chart-container">
<div class="chart-main"><div id="chartDiv"></div><div class="loading" id="loading"><div class="spinner"></div><p>در حال بارگذاری...</p></div></div>
<div class="chart-panel">
<button onclick="toggleIndicator('sma')" id="btnSMA">SMA</button>
<button onclick="toggleIndicator('ema')" id="btnEMA">EMA</button>
<button onclick="toggleIndicator('bb')" id="btnBB">BB</button>
<button onclick="toggleIndicator('rsi')" id="btnRSI">RSI</button>
<button onclick="toggleIndicator('macd')" id="btnMACD">MACD</button>
<button onclick="toggleIndicator('volume')" id="btnVolume" class="active">Vol</button>
<button onclick="toggleIndicator('atr')" id="btnATR">ATR</button>
<button onclick="toggleIndicator('ichimoku')" id="btnICHIMOKU">Ichi</button>
<button onclick="toggleIndicator('vwap')" id="btnVWAP">VWAP</button>
<button onclick="toggleIndicator('supertrend')" id="btnSUPER">Super</button>
<button class="btn-ai" onclick="toggleAI()" id="btnAI">🤖<br>AI</button>
<button class="btn-backtest" onclick="toggleBacktest()" id="btnBacktest">📊<br>BT</button>
</div>
</div>
</div>

<!-- Combined Panel -->
<div class="panel combined-panel" id="combinedPanel">
<button class="close-btn" onclick="togglePanel('combinedPanel')">×</button>
<h4>🚀 ULTIMATE HYBRID</h4>
<div id="combinedLoading" style="display:none;text-align:center;padding:15px;"><div class="spinner" style="width:24px;height:24px;"></div><p>در حال تحلیل...</p></div>
<div id="combinedResults">
<div id="tfSignalsList"></div>
<div class="combined-summary">
<div class="final-signal" id="combinedFinalSignal">—</div>
<div class="agreement" id="combinedAgreement">—</div>
<div style="margin-top:6px;color:#556677;">
<div>Entry: <span id="combinedEntry" style="color:#ff88ff;">—</span></div>
<div>SL: <span id="combinedSL" style="color:#ff1744;">—</span></div>
<div>TP: <span id="combinedTP" style="color:#00c853;">—</span></div>
</div>
</div>
</div>
</div>

<!-- AI Panel -->
<div class="panel ai-panel" id="aiPanel">
<button class="close-btn" onclick="togglePanel('aiPanel')">×</button>
<h4>🤖 AI Neural Engine</h4>
<div id="aiContent"><p style="color:#667788;">در انتظار داده...</p></div>
</div>

<!-- Backtest Panel -->
<div class="panel backtest-panel" id="backtestPanel">
<button class="close-btn" onclick="togglePanel('backtestPanel')">×</button>
<h4>⚡ ULTIMATE BACKTEST</h4>
<div>
<div class="bt-row"><span>ارز:</span><select class="bt-input" id="btSymbol"><option value="BTCUSDT">BTC/USDT</option><option value="ETHUSDT">ETH/USDT</option><option value="BNBUSDT">BNB/USDT</option><option value="XRPUSDT">XRP/USDT</option></select></div>
<div class="bt-row"><span>تایم‌فریم:</span><select class="bt-input" id="btTimeframe"><option value="1h">1H</option><option value="4h" selected>4H</option><option value="1d">1D</option></select></div>
<div class="bt-row"><span>دوره:</span><select class="bt-input" id="btPeriod"><option value="1M">1 ماه</option><option value="3M">3 ماه</option><option value="6M" selected>6 ماه</option><option value="1Y">1 سال</option></select></div>
<div class="bt-row"><span>سرمایه:</span><input class="bt-input" type="number" id="btCapital" value="1000"></div>
<div class="bt-row"><span>ریسک:</span><select class="bt-input" id="btRisk"><option value="0.01">1%</option><option value="0.02" selected>2%</option><option value="0.03">3%</option></select></div>
<button class="bt-run-btn" onclick="runBacktest()">🚀 اجرای بک تست</button>
</div>
<div id="backtestResults" style="display:none;margin-top:10px;">
<div class="bt-stat-row"><span>کل سیگنال‌ها:</span><span id="btTotal">—</span></div>
<div class="bt-stat-row"><span>سود:</span><span id="btWins" class="pos">—</span></div>
<div class="bt-stat-row"><span>ضرر:</span><span id="btLosses" class="neg">—</span></div>
<div class="bt-stat-row"><span>نرخ برد:</span><span id="btWinRate" class="info">—</span></div>
<div class="bt-stat-row"><span>سود/ضرر کل:</span><span id="btPnL">—</span></div>
<div class="bt-stat-row"><span>بالانس نهایی:</span><span id="btFinal" class="info">—</span></div>
<div class="bt-stat-row"><span>ROI:</span><span id="btROI">—</span></div>
<div class="equity-chart-container"><span class="equity-label">📈 منحنی سود</span><canvas id="equityChart"></canvas></div>
</div>
<div id="backtestLoading" style="display:none;text-align:center;padding:15px;"><div class="spinner" style="width:24px;height:24px;"></div><p>در حال اجرا...</p></div>
</div>

<!-- Demo Live Panel -->
<div class="panel demo-panel" id="demoPanel">
<button class="close-btn" onclick="togglePanel('demoPanel')">×</button>
<h4>📊 معاملات دمو زنده</h4>
<div>
<div class="demo-row"><span>موجودی:</span><input type="number" id="demoBalance" value="10000" style="background:#1a2a3a;border:1px solid #2a4a5a;color:#e0e0e0;padding:2px 6px;border-radius:3px;font-size:10px;width:80px;"></div>
<div class="demo-row"><span>تایم‌فریم:</span>
<select id="demoTimeframes" style="background:#1a2a3a;border:1px solid #2a4a5a;color:#e0e0e0;padding:2px 6px;border-radius:3px;font-size:10px;">
<option value="15m">15m</option>
<option value="1h" selected>1h</option>
<option value="4h">4h</option>
</select>
</div>
<button onclick="startDemo()" style="width:100%;margin-top:5px;background:linear-gradient(135deg,#00d4ff,#0088aa);border:none;color:#000;padding:6px;border-radius:5px;font-size:11px;font-weight:bold;cursor:pointer;">▶ شروع دمو زنده</button>
<button onclick="stopDemo()" style="width:100%;margin-top:3px;background:linear-gradient(135deg,#ff1744,#aa0022);border:none;color:#fff;padding:6px;border-radius:5px;font-size:11px;font-weight:bold;cursor:pointer;">⏹ توقف</button>
</div>
<div id="demoStatus" style="margin-top:8px;">
<div class="demo-row"><span>وضعیت:</span><span id="demoStatusText" style="color:#ff1744;">متوقف</span></div>
<div class="demo-row"><span>موجودی:</span><span class="value" id="demoBalanceDisplay">$10,000</span></div>
<div class="demo-row"><span>سود کل:</span><span class="value" id="demoTotalPnl">$0</span></div>
<div class="demo-row"><span>ROI:</span><span class="value" id="demoRoi">0%</span></div>
<div class="demo-row"><span>معاملات:</span><span id="demoTotalTrades">0</span></div>
</div>
<div id="demoOpenTrades" style="margin-top:8px;">
<h5 style="color:#00c853;font-size:10px;">📈 معاملات باز</h5>
<div id="openTradesList"></div>
</div>
<div id="demoClosedTrades" style="margin-top:8px;">
<h5 style="color:#ffaa00;font-size:10px;">📉 معاملات بسته</h5>
<div id="closedTradesList"></div>
</div>
</div>

<!-- Past Demo Panel -->
<div class="panel past-demo-panel" id="pastDemoPanel">
<button class="close-btn" onclick="togglePanel('pastDemoPanel')">×</button>
<h4>📜 دمو گذشته — شبیه‌سازی تاریخی</h4>
<div>
<div class="demo-row"><span>دوره:</span>
<select id="pastPeriod" style="background:#1a2a3a;border:1px solid #2a4a5a;color:#e0e0e0;padding:2px 6px;border-radius:3px;font-size:10px;">
<option value="1">1 ماه</option>
<option value="2">2 ماه</option>
<option value="3">3 ماه</option>
<option value="6" selected>6 ماه</option>
<option value="12">1 سال</option>
</select>
</div>
<div class="demo-row"><span>سرمایه اولیه:</span><input type="number" id="pastCapital" value="10000" style="background:#1a2a3a;border:1px solid #2a4a5a;color:#e0e0e0;padding:2px 6px;border-radius:3px;font-size:10px;width:80px;"></div>
<div class="demo-row"><span>تایم‌فریم‌ها:</span><span style="color:#ff8800;font-size:9px;">1h • 4h • 1d</span></div>
<div class="demo-row"><span>ارزها:</span><span style="color:#667788;font-size:9px;">۱۰ ارز برتر</span></div>
<button onclick="runPastDemo()" style="width:100%;margin-top:5px;background:linear-gradient(135deg,#ff8800,#cc6600);border:none;color:#000;padding:6px;border-radius:5px;font-size:11px;font-weight:bold;cursor:pointer;">🚀 اجرای دمو گذشته</button>
</div>
<div id="pastDemoResults" style="display:none;margin-top:10px;">
<div class="demo-row"><span>کل معاملات:</span><span id="pastTotalTrades">—</span></div>
<div class="demo-row"><span>سود:</span><span id="pastWins" class="value profit">—</span></div>
<div class="demo-row"><span>ضرر:</span><span id="pastLosses" class="value loss">—</span></div>
<div class="demo-row"><span>نرخ برد:</span><span id="pastWinRate" style="color:#ff88ff;">—</span></div>
<div class="demo-row"><span>سود کل:</span><span id="pastTotalPnl" class="value">—</span></div>
<div class="demo-row"><span>بالانس نهایی:</span><span id="pastFinalBalance" style="color:#ff8800;">—</span></div>
<div class="demo-row"><span>ROI:</span><span id="pastRoi" style="color:#ff8800;">—</span></div>
<div class="equity-chart-container" style="margin-top:8px;"><span class="equity-label">📈 منحنی سود گذشته</span><canvas id="pastEquityChart"></canvas></div>
</div>
<div id="pastDemoLoading" style="display:none;text-align:center;padding:15px;"><div class="spinner" style="width:24px;height:24px;border-top-color:#ff8800;"></div><p>در حال اجرای دمو گذشته...</p></div>
</div>

<div class="status-bar">
<span id="statusExchange">در حال اتصال...</span>
<span id="statusCandles">0</span>
<span id="liveStatus">⏹ متوقف</span>
<span>v9.0</span>
</div>

<script>
// ==================== متغیرهای سراسری ====================
let chart=null,candleSeries=null,volumeSeries=null;
let currentData=[],activeIndicators={volume:true};
let currentExchange='Binance';
let liveActive=false;
let demoInterval=null;

// ==================== توابع ====================
function selectExchange(exchange){
    currentExchange=exchange;
    document.querySelectorAll('.btn-exchange').forEach(b=>b.classList.remove('active'));
    document.querySelectorAll('.btn-exchange').forEach(b=>{if(b.textContent===exchange)b.classList.add('active');});
    document.getElementById('currentExchange').textContent=exchange;
    loadChart();
}

function toggleMode(mode){
    if(mode==='real'){
        alert('💰 حالت واقعی: در حال توسعه...');
        return;
    }
    document.getElementById('btnModeDemo').classList.add('active');
    document.getElementById('btnModeReal').classList.remove('active');
    document.getElementById('demoPanel').classList.add('show');
}

function toggleLive(){
    liveActive=!liveActive;
    const btn=document.getElementById('btnLive');
    const status=document.getElementById('liveStatus');
    if(liveActive){
        btn.textContent='⏹ زنده';
        btn.classList.add('active');
        status.innerHTML='🟢 زنده';
        document.getElementById('demoPanel').classList.add('show');
        startDemo();
    }else{
        btn.textContent='▶ زنده';
        btn.classList.remove('active');
        status.innerHTML='⏹ متوقف';
        stopDemo();
    }
}

function togglePastDemo(){
    const panel=document.getElementById('pastDemoPanel');
    panel.classList.toggle('show');
    const btn=document.getElementById('btnPast');
    btn.classList.toggle('active');
}

function togglePanel(id){
    document.getElementById(id).classList.toggle('show');
}

function toggleIndicator(name){
    activeIndicators[name]=!activeIndicators[name];
    const btn=document.getElementById('btn'+name.toUpperCase());
    if(btn)btn.classList.toggle('active',activeIndicators[name]);
    updateIndicators();
}

function toggleAI(){
    const panel=document.getElementById('aiPanel');
    panel.classList.toggle('show');
}

function toggleBacktest(){
    const panel=document.getElementById('backtestPanel');
    panel.classList.toggle('show');
}

function initChart(){
    const c=document.getElementById('chartDiv');
    chart=LightweightCharts.createChart(c,{
        layout:{background:{color:'#050810'},textColor:'#667788'},
        grid:{vertLines:{color:'rgba(26,42,58,0.2)'},horzLines:{color:'rgba(26,42,58,0.2)'}},
        crosshair:{mode:LightweightCharts.CrosshairMode.Normal},
        rightPriceScale:{borderColor:'#1a2a3a'},
        timeScale:{borderColor:'#1a2a3a',timeVisible:true}
    });
    candleSeries=chart.addCandlestickSeries({upColor:'#00c853',downColor:'#ff1744'});
    volumeSeries=chart.addHistogramSeries({color:'#ff00ff',priceFormat:{type:'volume'},priceScaleId:'',scaleMargins:{top:0.88,bottom:0}});
    chart.priceScale('').applyOptions({scaleMargins:{top:0.05,bottom:0.35}});
    chart.timeScale().fitContent();
}

function updateIndicators(){}

async function loadChart(){
    const symbol=document.getElementById('symbolSelect').value;
    const tfBtn=document.querySelector('.tf-btn.active');
    const tf=tfBtn?tfBtn.dataset.tf:'ultimate';
    const limit=document.getElementById('limitSelect').value;
    document.getElementById('loading').classList.remove('hidden');
    document.getElementById('statusExchange').textContent='در حال بارگذاری...';
    
    if(tf==='ultimate'){
        document.getElementById('loading').classList.add('hidden');
        document.getElementById('combinedPanel').classList.add('show');
        loadUltimateAnalysis();
        return;
    }
    document.getElementById('combinedPanel').classList.remove('show');
    
    try{
        const res=await fetch(`/api/candles?symbol=${symbol}&timeframe=${tf}&limit=${limit}&exchange=${currentExchange}`);
        const data=await res.json();
        if(data.success&&data.data&&data.data.length>0){
            currentData=data.data;
            if(!chart)initChart();
            candleSeries.setData(data.data.map(d=>({time:d.time,open:d.open,high:d.high,low:d.low,close:d.close})));
            chart.timeScale().fitContent();
            const last=data.data[data.data.length-1],first=data.data[0];
            const change=((last.close-first.open)/first.open*100);
            const isUp=change>=0,dec=last.close>1000?2:6;
            document.getElementById('mainPrice').textContent=last.close.toFixed(dec);
            document.getElementById('mainPrice').className='price '+(isUp?'up':'down');
            document.getElementById('priceChange').textContent=(isUp?'+':'')+change.toFixed(2)+'%';
            document.getElementById('highPrice').textContent=Math.max(...data.data.map(d=>d.high)).toFixed(dec);
            document.getElementById('lowPrice').textContent=Math.min(...data.data.map(d=>d.low)).toFixed(dec);
            document.getElementById('volumeInfo').textContent=(data.data.reduce((s,d)=>s+d.volume,0)/1000).toFixed(1)+'K';
            document.getElementById('currentExchange').textContent=data.exchange;
            document.getElementById('statusExchange').textContent='✅ '+data.exchange;
            document.getElementById('statusCandles').textContent=data.count;
            document.getElementById('loading').classList.add('hidden');
        }else{
            document.getElementById('statusExchange').textContent='❌ خطا';
            document.getElementById('loading').classList.remove('hidden');
        }
    }catch(e){
        document.getElementById('statusExchange').textContent='❌ خطا';
        document.getElementById('loading').classList.remove('hidden');
    }
}

async function loadUltimateAnalysis(){
    const symbol=document.getElementById('symbolSelect').value;
    const loading=document.getElementById('combinedLoading');
    const results=document.getElementById('combinedResults');
    const tfList=document.getElementById('tfSignalsList');
    loading.style.display='block';
    results.style.display='none';
    try{
        const res=await fetch(`/api/combined?symbol=${symbol}&exchange=${currentExchange}`);
        const data=await res.json();
        if(data.success){
            let html='';
            let longCount=0,shortCount=0,neutralCount=0,strongLong=0,strongShort=0;
            let totalConf=0,validCount=0;
            for(const[tf,result]of Object.entries(data.results)){
                if(!result.analysis)continue;
                const a=result.analysis;
                if(a.signal.includes('STRONG LONG')){strongLong++;longCount++;}
                else if(a.signal==='LONG')longCount++;
                else if(a.signal.includes('STRONG SHORT')){strongShort++;shortCount++;}
                else if(a.signal==='SHORT')shortCount++;
                else neutralCount++;
                totalConf+=a.confidence;
                validCount++;
                html+=`<div class="tf-signal-row"><span>${tf}</span><span class="tf-signal ${a.signalClass}">${a.signal.replace('STRONG ','')}</span> <span>${a.confidence}%</span></div>`;
            }
            tfList.innerHTML=html;
            const finalEl=document.getElementById('combinedFinalSignal');
            const agreeEl=document.getElementById('combinedAgreement');
            const entryEl=document.getElementById('combinedEntry');
            const slEl=document.getElementById('combinedSL');
            const tpEl=document.getElementById('combinedTP');
            const total=longCount+shortCount+neutralCount;
            const avgConf=validCount>0?Math.round(totalConf/validCount):0;
            let finalSig,cls;
            if(strongLong>=3&&longCount>shortCount){finalSig=`🔺 STRONG LONG (${avgConf}%)`;cls='long';}
            else if(strongShort>=3&&shortCount>longCount){finalSig=`🔻 STRONG SHORT (${avgConf}%)`;cls='short';}
            else if(longCount>shortCount){finalSig=`🔺 LONG (${avgConf}%)`;cls='long';}
            else if(shortCount>longCount){finalSig=`🔻 SHORT (${avgConf}%)`;cls='short';}
            else{finalSig=`⚖️ NEUTRAL (${avgConf}%)`;cls='neutral';}
            finalEl.textContent=finalSig;
            finalEl.className='final-signal '+cls;
            agreeEl.textContent=`⚡ ${strongLong}×StrongLong • ${longCount}×Long • ${strongShort}×StrongShort • ${shortCount}×Short • ${neutralCount}×Neutral`;
            const refData=data.results['4h']?.analysis||data.results['1h']?.analysis;
            if(refData){
                entryEl.textContent=refData.entry.toFixed(refData.entry>1000?2:6);
                slEl.textContent=refData.sl.toFixed(refData.sl>1000?2:6);
                tpEl.textContent=refData.tp1.toFixed(refData.tp1>1000?2:6);
            }
            loading.style.display='none';
            results.style.display='block';
        }
    }catch(e){loading.style.display='none';tfList.innerHTML='<div style="color:#ff1744;">خطا</div>';results.style.display='block';}
}

async function runBacktest(){
    const symbol=document.getElementById('btSymbol').value;
    const timeframe=document.getElementById('btTimeframe').value;
    const period=document.getElementById('btPeriod').value;
    const capital=parseFloat(document.getElementById('btCapital').value)||1000;
    const risk=parseFloat(document.getElementById('btRisk').value)||0.02;
    
    document.getElementById('backtestLoading').style.display='block';
    document.getElementById('backtestResults').style.display='none';
    
    let limit=500;
    if(period==='1M')limit=200;
    else if(period==='3M')limit=400;
    else if(period==='6M')limit=600;
    else if(period==='1Y')limit=1000;
    
    try{
        const res=await fetch(`/api/backtest?symbol=${symbol}&timeframe=${timeframe}&capital=${capital}&risk=${risk}&limit=${limit}&exchange=${currentExchange}`);
        const data=await res.json();
        if(!data.success){alert('خطا');document.getElementById('backtestLoading').style.display='none';return;}
        if(data.total===0){alert('هیچ معامله‌ای انجام نشد');document.getElementById('backtestLoading').style.display='none';return;}
        
        document.getElementById('btTotal').textContent=data.total;
        document.getElementById('btWins').textContent=data.wins;
        document.getElementById('btLosses').textContent=data.losses;
        document.getElementById('btWinRate').textContent=data.winRate+'%';
        document.getElementById('btPnL').textContent=(data.totalPnL>=0?'+':'')+data.totalPnL.toFixed(2)+'%';
        document.getElementById('btFinal').textContent='$'+data.finalBalance.toFixed(2);
        document.getElementById('btROI').textContent=data.roi.toFixed(2)+'%';
        
        document.getElementById('backtestLoading').style.display='none';
        document.getElementById('backtestResults').style.display='block';
        drawEquityChart(data.equityCurve,capital,'equityChart');
    }catch(e){alert('خطا');document.getElementById('backtestLoading').style.display='none';}
}

function drawEquityChart(equityCurve,initialCapital,canvasId){
    const canvas=document.getElementById(canvasId);
    if(!canvas)return;
    const ctx=canvas.getContext('2d');
    const dpr=window.devicePixelRatio||1;
    const rect=canvas.getBoundingClientRect();
    canvas.width=rect.width*dpr;
    canvas.height=rect.height*dpr;
    ctx.scale(dpr,dpr);
    const w=rect.width,h=rect.height;
    const pad={top:18,right:8,bottom:22,left:45};
    const cw=w-pad.left-pad.right,ch=h-pad.top-pad.bottom;
    ctx.fillStyle='#0a0e17';ctx.fillRect(0,0,w,h);
    if(!equityCurve||equityCurve.length<2)return;
    const minBal=Math.min(...equityCurve.map(e=>e.balance),initialCapital*0.85);
    const maxBal=Math.max(...equityCurve.map(e=>e.balance),initialCapital*1.15);
    const range=maxBal-minBal||1;
    ctx.strokeStyle='rgba(26,42,58,0.3)';ctx.lineWidth=1;
    for(let i=0;i<=4;i++){const y=pad.top+(ch/4)*i;ctx.beginPath();ctx.moveTo(pad.left,y);ctx.lineTo(w-pad.right,y);ctx.stroke();ctx.fillStyle='#445566';ctx.font='8px monospace';ctx.textAlign='right';ctx.fillText('$'+(maxBal-(range/4)*i).toFixed(0),pad.left-3,y+2);}
    const isProfit=equityCurve[equityCurve.length-1].balance>=initialCapital;
    ctx.strokeStyle=isProfit?'#ff8800':'#ff1744';
    ctx.lineWidth=2.5;
    ctx.beginPath();
    for(let i=0;i<equityCurve.length;i++){const x=pad.left+(i/(equityCurve.length-1))*cw;const y=pad.top+ch-((equityCurve[i].balance-minBal)/range)*ch;if(i===0)ctx.moveTo(x,y);else ctx.lineTo(x,y);}
    ctx.stroke();
    const iy=pad.top+ch-((initialCapital-minBal)/range)*ch;
    ctx.strokeStyle='#ffaa00';ctx.lineWidth=1;ctx.setLineDash([4,4]);
    ctx.beginPath();ctx.moveTo(pad.left,iy);ctx.lineTo(w-pad.right,iy);ctx.stroke();ctx.setLineDash([]);
    ctx.fillStyle='#ffaa00';ctx.font='8px monospace';
    ctx.fillText('Start: $'+initialCapital.toFixed(0),w-pad.right-70,iy-3);
    ctx.fillStyle=isProfit?'#ff8800':'#ff1744';
    ctx.fillText('End: $'+equityCurve[equityCurve.length-1].balance.toFixed(0),w-pad.right-70,pad.top+8);
}

async function startDemo(){
    const balance=parseFloat(document.getElementById('demoBalance').value)||10000;
    const timeframe=document.getElementById('demoTimeframes').value;
    const timeframes=[timeframe];
    
    try{
        const res=await fetch('/api/demo/start',{
            method:'POST',
            headers:{'Content-Type':'application/json'},
            body:JSON.stringify({balance,timeframes,exchange:currentExchange})
        });
        const data=await res.json();
        if(data.success){
            document.getElementById('demoStatusText').textContent='▶ فعال';
            document.getElementById('demoStatusText').style.color='#00c853';
            document.getElementById('demoBalanceDisplay').textContent='$'+data.balance.toFixed(2);
            if(demoInterval)clearInterval(demoInterval);
            demoInterval=setInterval(updateDemoStatus,5000);
            updateDemoStatus();
        }
    }catch(e){alert('خطا: '+e.message);}
}

async function stopDemo(){
    try{
        await fetch('/api/demo/stop',{method:'POST'});
        document.getElementById('demoStatusText').textContent='⏹ متوقف';
        document.getElementById('demoStatusText').style.color='#ff1744';
        if(demoInterval){clearInterval(demoInterval);demoInterval=null;}
    }catch(e){}
}

async function updateDemoStatus(){
    try{
        const res=await fetch('/api/demo/status');
        const data=await res.json();
        if(data.success){
            document.getElementById('demoBalanceDisplay').textContent='$'+data.balance.toFixed(2);
            document.getElementById('demoTotalPnl').textContent='$'+data.totalPnl.toFixed(2);
            document.getElementById('demoTotalPnl').style.color=data.totalPnl>=0?'#00c853':'#ff1744';
            document.getElementById('demoRoi').textContent=data.roi.toFixed(2)+'%';
            document.getElementById('demoRoi').style.color=data.roi>=0?'#00c853':'#ff1744';
            document.getElementById('demoTotalTrades').textContent=data.totalTrades;
            
            let openHtml='';
            if(data.openTrades.length===0){
                openHtml='<div style="color:#667788;">هیچ معامله‌ای باز نیست</div>';
            }else{
                data.openTrades.forEach(t=>{
                    openHtml+=`<div class="trade-item"><span class="symbol">${t.symbol}</span> ${t.isLong?'🔺 LONG':'🔻 SHORT'} @ ${t.entry.toFixed(2)} | PnL: <span class="pnl ${t.pnl>=0?'profit':'loss'}">${t.pnl.toFixed(2)}%</span></div>`;
                });
            }
            document.getElementById('openTradesList').innerHTML=openHtml;
            
            let closedHtml='';
            if(data.closedTrades.length===0){
                closedHtml='<div style="color:#667788;">هیچ معامله‌ای بسته نشده</div>';
            }else{
                data.closedTrades.slice(-5).reverse().forEach(t=>{
                    closedHtml+=`<div class="trade-item"><span class="symbol">${t.symbol||'???'}</span> ${t.isLong?'🔺 LONG':'🔻 SHORT'} | PnL: <span class="pnl ${t.pnl>=0?'profit':'loss'}">${t.pnl.toFixed(2)}%</span></div>`;
                });
            }
            document.getElementById('closedTradesList').innerHTML=closedHtml;
        }
    }catch(e){}
}

async function runPastDemo(){
    const period=parseInt(document.getElementById('pastPeriod').value)||6;
    const capital=parseFloat(document.getElementById('pastCapital').value)||10000;
    
    document.getElementById('pastDemoLoading').style.display='block';
    document.getElementById('pastDemoResults').style.display='none';
    
    try{
        const res=await fetch('/api/pastdemo',{
            method:'POST',
            headers:{'Content-Type':'application/json'},
            body:JSON.stringify({period:period, capital:capital, exchange:currentExchange})
        });
        const data=await res.json();
        if(data.success){
            document.getElementById('pastTotalTrades').textContent=data.totalTrades;
            document.getElementById('pastWins').textContent=data.wins;
            document.getElementById('pastLosses').textContent=data.losses;
            document.getElementById('pastWinRate').textContent=data.winRate+'%';
            document.getElementById('pastTotalPnl').textContent=(data.totalPnL>=0?'+':'')+data.totalPnL.toFixed(2)+'%';
            document.getElementById('pastTotalPnl').style.color=data.totalPnL>=0?'#00c853':'#ff1744';
            document.getElementById('pastFinalBalance').textContent='$'+data.finalBalance.toFixed(2);
            document.getElementById('pastRoi').textContent=data.roi.toFixed(2)+'%';
            document.getElementById('pastRoi').style.color=data.roi>=0?'#00c853':'#ff1744';
            
            document.getElementById('pastDemoLoading').style.display='none';
            document.getElementById('pastDemoResults').style.display='block';
            drawEquityChart(data.equityCurve,capital,'pastEquityChart');
        }else{
            alert('خطا: '+data.error);
            document.getElementById('pastDemoLoading').style.display='none';
        }
    }catch(e){alert('خطا: '+e.message);document.getElementById('pastDemoLoading').style.display='none';}
}

// ==================== رویدادها ====================
document.getElementById('symbolSelect').addEventListener('change',loadChart);
document.getElementById('limitSelect').addEventListener('change',loadChart);
document.querySelectorAll('.tf-btn').forEach(btn=>{
    btn.addEventListener('click',function(){
        document.querySelectorAll('.tf-btn').forEach(b=>b.classList.remove('active'));
        this.classList.add('active');
        loadChart();
    });
});

setTimeout(loadChart, 500);
</script>
</body>
</html>
"""

# ==================== RUN SERVER ====================
if __name__ == "__main__":
    print("=" * 60)
    print("🧠 Brain Tunnel v9.0 - Engine Ready")
    print("=" * 60)
    print(f"🌐 Server: http://0.0.0.0:{PORT}")
    print("=" * 60)
    print("✅ Engine running on Python")
    print("✅ All APIs ready")
    print("✅ Full UI loaded")
    print("=" * 60)
    app.run(host="0.0.0.0", port=PORT, debug=False, threaded=True)