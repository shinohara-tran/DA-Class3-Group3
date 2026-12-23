"""Bounded OHLCV storage; reject invalid bars, keep event-time ordering."""
from datetime import datetime
import heapq
import math
import threading

SYMBOLS = ('BTC/USD','ETH/USD','SOL/USD','LTC/USD','DOGE/USD')
WINDOWS = {'1s':1,'5s':5,'1m':60}
# NIII-4: tin crypto chi vai tin/ngay; 300 nen 1m (5 gio) gan nhu khong trung tin nao. Nen 1m giu 24 gio.
KEEP = {'1s':300,'5s':720,'1m':1440}

def timestamp(value):
    date = datetime.fromisoformat(value.replace('Z','+00:00'))
    if date.tzinfo is None:
        raise ValueError('Timestamp must contain timezone')
    return date

def validate_bar(data):
    bar = dict(data)
    if bar.get('symbol') not in SYMBOLS or bar.get('window') not in WINDOWS:
        raise ValueError('Unknown symbol or window')
    start,end = timestamp(bar['window_start']), timestamp(bar['window_end'])
    if (end-start).total_seconds() != WINDOWS[bar['window']]:
        raise ValueError('Window duration mismatch')
    timestamp(bar['processed_at'])
    for key in ('open','high','low','close','volume','vwap'):
        value = bar[key]
        if isinstance(value,bool) or not isinstance(value,(int,float)) or not math.isfinite(value):
            raise ValueError('Nonfinite/nonnumeric OHLCV')
    if min(bar[k] for k in ('open','high','low','close','vwap')) <= 0 or bar['volume'] < 0:
        raise ValueError('Invalid price/volume')
    if not bar['low'] <= min(bar['open'],bar['close']) <= max(bar['open'],bar['close']) <= bar['high']:
        raise ValueError('Inconsistent OHLC')
    # SUM(price * size) / SUM(size) may differ from an endpoint by a few ulps.
    below = bar['vwap'] < bar['low'] and not math.isclose(bar['vwap'],bar['low'],rel_tol=1e-12,abs_tol=1e-12)
    above = bar['vwap'] > bar['high'] and not math.isclose(bar['vwap'],bar['high'],rel_tol=1e-12,abs_tol=1e-12)
    if below or above:
        raise ValueError('VWAP outside bar')
    if type(bar['trade_count']) is not int or bar['trade_count'] < 0:
        raise ValueError('Invalid trade count')
    return bar

LATENCY_BARS = 50

class BarStore:
    def __init__(self,limits=None):
        self.limits=dict(KEEP if limits is None else limits)
        self.bars={}
        self.lock=threading.Lock()
        self.rejected=0
        self.received=0
        self.arrivals={name:[] for name in WINDOWS}  # NIII-2: (lúc nến đến topic, độ trễ giây) của các nến mới nhất
        self.off_clock={name:0 for name in WINDOWS}  # NIII-2: lần cuối nhận nến không theo đồng hồ thật

    def add(self,data,arrived=None):
        try:
            bar=validate_bar(data)
        except (KeyError,TypeError,ValueError,AttributeError):
            with self.lock: self.rejected+=1
            return False
        key=(bar['symbol'],bar['window'])
        # Canonical instant makes timezone-equivalent timestamps deduplicate.
        instant=timestamp(bar['window_start']).timestamp()
        with self.lock:
            # Chỉ tính lần đến đầu tiên: job Flink chạy lại phát lại nến cũ, không phải nến trễ.
            if arrived is not None and instant not in self.bars.get(key,{}):
                heap,late=self.arrivals[bar['window']],arrived-timestamp(bar['window_end']).timestamp()
                if -1<=late<=3600:
                    heapq.heappush(heap,(arrived,late))
                    if len(heap)>LATENCY_BARS: heapq.heappop(heap)
                else:  # replay giữ giờ cũ hoặc chạy nhanh hơn đồng hồ: hiệu hai mốc không phải độ trễ
                    self.off_clock[bar['window']]=max(self.off_clock[bar['window']],arrived)
            bucket=self.bars.setdefault(key,{})
            bucket[instant]=bar
            for old in sorted(bucket)[:-self.limits[bar['window']]]: del bucket[old]
            self.received+=1
        return True

    def snapshot(self,symbol,window):
        with self.lock:
            bucket=self.bars.get((symbol,window),{})
            return [dict(bucket[t]) for t in sorted(bucket)], self.received,self.rejected

    def latency(self,window):
        """NIII-2: p50/p95 độ trễ (nến đến topic - cuối cửa sổ) của các nến mới nhất, gộp 5 coin."""
        with self.lock:
            heap,off_clock=list(self.arrivals[window]),self.off_clock[window]
        last=max(heap)[0] if heap else 0
        if off_clock>last or not heap:
            return {'n':0,'simulated':off_clock>last}
        real=sorted(seconds for at,seconds in heap if last-at<=3600)  # không trộn với lần chạy trước
        rank=lambda q:real[math.ceil(q*len(real))-1]
        return {'n':len(real),'p50':rank(.5),'p95':rank(.95),'max':real[-1],'values':real,'last':last}

class LiveBars:
    def __init__(self,brokers,store=None,topics=("crypto.ohlcv",)):
        self.topics=topics
        self.store=BarStore() if store is None else store
        self.error=''
        self.stop=threading.Event()
        self.thread=threading.Thread(target=self._run,args=(brokers,),daemon=True)
        self.thread.start()

    def _run(self,brokers):
        import json
        try:
            from kafka import KafkaConsumer
        except Exception as exc:
            self.error=f'{type(exc).__name__}: {exc}'
            return
        while not self.stop.is_set():
            consumer=None
            try:
                # A read-only independent consumer: no shared group or committed offsets.
                consumer=KafkaConsumer(*self.topics,bootstrap_servers=brokers.split(','),
                    group_id=None,enable_auto_commit=False,auto_offset_reset='earliest',
                    api_version_auto_timeout_ms=5000,request_timeout_ms=15000)
                import time
                last_ok=time.monotonic()
                while not self.stop.is_set():
                    batch=consumer.poll(timeout_ms=500,max_records=500)
                    if batch:
                        last_ok=time.monotonic()
                        self.error=''
                    elif time.monotonic()-last_ok>10:
                        # A quiet topic is normal. Probe broker offsets before reconnecting.
                        assigned=consumer.assignment()
                        if not assigned:
                            raise ConnectionError('Chưa nhận phân vùng')
                        consumer.end_offsets(assigned)
                        last_ok=time.monotonic()
                        self.error=''
                    for messages in batch.values():
                        for message in messages:
                            try:
                                value=json.loads(message.value)
                                if not isinstance(value,dict): raise ValueError('Not an object')
                                if message.topic != 'crypto.ohlcv':
                                    value['_topic']=message.topic
                                late=(message.timestamp/1000,) if message.topic == 'crypto.ohlcv' else ()
                                if self.store.add(value,*late): self.error=''
                            except (ValueError,TypeError,UnicodeDecodeError):
                                with self.store.lock: self.store.rejected+=1
            except Exception as exc:
                self.error=f'{type(exc).__name__}: {exc}'
            finally:
                if consumer is not None: consumer.close()
            self.stop.wait(5)

    def close(self):
        self.stop.set()
        self.thread.join(timeout=3)


class SignalStore:
    def __init__(self):
        self.lock = threading.Lock()
        self.rejected = 0
        self.items = {}

    def add(self, value):
        from urllib.parse import urlsplit
        try:
            news = value['_topic'] == 'news.sentiment'
            at = timestamp(value['published_at' if news else 'timestamp'])
            score = float(value['score' if news else 'z_score'])
            if not math.isfinite(score):
                raise ValueError
            if news:
                from news_producer import drop_lookalikes  # tin đã chấm bằng bộ lọc cũ vẫn còn trong topic
                symbols = set(drop_lookalikes(value['title'],value['symbols'])).intersection(SYMBOLS)
                key = str(value['news_id'])
                link = urlsplit(value['url'])
                if (abs(score)>1 or not symbols or not value['title'].strip()
                        or link.scheme not in ('http','https') or not link.hostname
                        or value['label'] not in ('positive','negative','neutral')):
                    raise ValueError
            else:
                symbols = {value['symbol']}
                key = (at,value['window'])
                if (value['_topic']!='crypto.alerts' or value['symbol'] not in SYMBOLS
                        or value['window'] not in WINDOWS or not math.isfinite(float(value['price']))
                        or not 0 < float(value['threshold']) < abs(score)):
                    raise ValueError
        except (TypeError, KeyError, ValueError, AttributeError, OverflowError):
            with self.lock:
                self.rejected += 1
            return False
        with self.lock:
            for coin in symbols:
                bucket = self.items.setdefault((coin,news),{})
                bucket[key] = dict(value, at=at, number=score)
                if len(bucket)>1000:
                    del bucket[min(bucket,key=lambda k:bucket[k]['at'])]
        return True

    def snapshot(self, coin):
        with self.lock:
            return tuple(sorted(self.items.get((coin,kind),{}).values(),
                                key=lambda item:item['at'], reverse=True)
                         for kind in (True,False))


def sentiment_points(news, rows):
    start=timestamp(rows[0]['window_start'])
    end=timestamp(rows[-1]['window_end'])
    for item in reversed(news):
        if start <= item['at'] < end:
            yield item['at'],item
