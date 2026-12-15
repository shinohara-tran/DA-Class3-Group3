"""Task III08: gom trade trong crypto.trades thanh nen OHLCV theo tumbling window 1s, 5s, 1m
(event time + watermark) va ghi vao topic crypto.ohlcv dung schema docs/schema.md muc 2.2.

Chay trong cum Flink (xem part3/flink/docker-compose.yml):
    flink run -d -py /opt/part3/flink/flink_ohlcv.py
Doi chieu ket qua: python part3/flink/check_ohlcv.py --trades <file JSONL da replay>
"""

import os

from pyflink.table import EnvironmentSettings, TableEnvironment

BOOTSTRAP = os.getenv("REDPANDA_INTERNAL", "redpanda:9092")
WINDOWS = {"1s": "INTERVAL '1' SECOND", "5s": "INTERVAL '5' SECOND", "1m": "INTERVAL '1' MINUTE"}
ISO_S = "'yyyy-MM-dd''T''HH:mm:ss''Z'''"  # moc cua so tron giay, schema 2.2 khong co mili-giay
ISO_MS = "'yyyy-MM-dd''T''HH:mm:ss.SSS''Z'''"


def main() -> None:
    t_env = TableEnvironment.create(EnvironmentSettings.in_streaming_mode())
    conf = t_env.get_config()
    conf.set("table.local-time-zone", "UTC")  # processed_at = CURRENT_TIMESTAMP phai ra gio UTC
    # coin nao im lang (partition khong co tin) thi bo qua khi tinh watermark, neu khong cua so khong bao gio dong
    conf.set("table.exec.source.idle-timeout", "5 s")

    t_env.execute_sql(f"""
        CREATE TABLE trades (
            event_type  STRING,
            symbol      STRING,
            price       DOUBLE,
            size        DOUBLE,
            `timestamp` STRING,
            ts AS TO_TIMESTAMP(REPLACE(REPLACE(`timestamp`, 'T', ' '), 'Z', ''), 'yyyy-MM-dd HH:mm:ss.SSS'),
            WATERMARK FOR ts AS ts - INTERVAL '2' SECOND
        ) WITH (
            'connector' = 'kafka',
            'topic' = 'crypto.trades',
            'properties.bootstrap.servers' = '{BOOTSTRAP}',
            'properties.group.id' = 'flink-ohlcv',
            'scan.startup.mode' = 'earliest-offset',
            'format' = 'json',
            'json.ignore-parse-errors' = 'true'
        )
    """)

    t_env.execute_sql(f"""
        CREATE TABLE ohlcv (
            symbol       STRING,
            `window`     STRING,
            window_start STRING,
            window_end   STRING,
            `open`       DOUBLE,
            high         DOUBLE,
            low          DOUBLE,
            `close`      DOUBLE,
            volume       DOUBLE,
            trade_count  BIGINT,
            vwap         DOUBLE,
            processed_at STRING
        ) WITH (
            'connector' = 'kafka',
            'topic' = 'crypto.ohlcv',
            'properties.bootstrap.servers' = '{BOOTSTRAP}',
            'key.format' = 'raw',
            'key.fields' = 'symbol',
            'value.format' = 'json',
            'value.fields-include' = 'ALL'
        )
    """)

    # shortcut: open/close lay theo thu tu tin den (FIRST_VALUE/LAST_VALUE), dung khi moi coin nam 1 partition
    # va tin den dung thu tu thoi gian (producer, replay deu vay); tin den lech thu tu trong 2s se lam sai open/close,
    # khi do doi sang window deduplication (ROW_NUMBER theo ts)
    selects = [f"""
        SELECT symbol, '{name}',
               DATE_FORMAT(window_start, {ISO_S}), DATE_FORMAT(window_end, {ISO_S}),
               FIRST_VALUE(price), MAX(price), MIN(price), LAST_VALUE(price),
               SUM(size), COUNT(*),
               SUM(price * size) / NULLIF(SUM(size), 0),
               DATE_FORMAT(CURRENT_TIMESTAMP, {ISO_MS})
        FROM TABLE(TUMBLE(TABLE trades, DESCRIPTOR(ts), {size}))
        WHERE event_type = 'trade'
        GROUP BY symbol, window_start, window_end
    """ for name, size in WINDOWS.items()]

    t_env.execute_sql("INSERT INTO ohlcv " + " UNION ALL ".join(selects))


if __name__ == "__main__":
    main()
