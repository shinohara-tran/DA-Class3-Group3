"""Task III07: job thu PyFlink doc topic crypto.trades tu Redpanda va in ra log TaskManager.

Muc dich: kiem tra image Flink co du PyFlink + Kafka connector, va doc dung schema (docs/schema.md 2.1).
Chay trong cum Flink (xem part3/flink/docker-compose.yml):
    flink run -d -py /opt/part3/flink/smoke_read_trades.py
Xem ket qua: docker logs -f flink-taskmanager
"""

import os

from pyflink.table import EnvironmentSettings, TableEnvironment

BOOTSTRAP = os.getenv("REDPANDA_INTERNAL", "redpanda:9092")


def main() -> None:
    t_env = TableEnvironment.create(EnvironmentSettings.in_streaming_mode())

    # `timestamp` la tu khoa SQL nen phai dat trong dau `; ts la event time cho III08 (watermark 2s)
    # shortcut: mau .SSS bat buoc 3 chu so mili-giay (producer/replay luon ghi du); ban ghi thieu -> ts NULL
    t_env.execute_sql(f"""
        CREATE TABLE trades (
            event_type  STRING,
            symbol      STRING,
            price       DOUBLE,
            size        DOUBLE,
            `timestamp` STRING,
            trade_id    STRING,
            taker_side  STRING,
            ingested_at STRING,
            ts AS TO_TIMESTAMP(REPLACE(REPLACE(`timestamp`, 'T', ' '), 'Z', ''), 'yyyy-MM-dd HH:mm:ss.SSS'),
            WATERMARK FOR ts AS ts - INTERVAL '2' SECOND
        ) WITH (
            'connector' = 'kafka',
            'topic' = 'crypto.trades',
            'properties.bootstrap.servers' = '{BOOTSTRAP}',
            'properties.group.id' = 'flink-smoke',
            'scan.startup.mode' = 'earliest-offset',
            'format' = 'json',
            'json.ignore-parse-errors' = 'true'
        )
    """)

    t_env.execute_sql("CREATE TABLE out_print WITH ('connector' = 'print') LIKE trades (EXCLUDING ALL)")
    t_env.execute_sql("""
        INSERT INTO out_print
        SELECT event_type, symbol, price, size, `timestamp`, trade_id, taker_side, ingested_at
        FROM trades
    """)


if __name__ == "__main__":
    main()
