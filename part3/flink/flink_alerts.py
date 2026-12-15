"""Task III09: doc nen tu crypto.ohlcv (job III08), tinh log-return giua 2 nen lien tiep, do bien dong
(std log-return tren cua so truot N nen truoc do) va ghi canh bao vao crypto.alerts khi |z| > 3
(schema docs/schema.md muc 2.3). VWAP da co san trong tung nen cua crypto.ohlcv (III08).

Chay sau flink_ohlcv.py, trong cum Flink (xem part3/flink/docker-compose.yml):
    flink run -d -py /opt/part3/flink/flink_alerts.py
Doi chieu ket qua: python part3/flink/check_alerts.py
"""

import os

from pyflink.table import EnvironmentSettings, TableEnvironment

BOOTSTRAP = os.getenv("REDPANDA_INTERNAL", "redpanda:9092")
N = 20            # so log-return truoc do dung de tinh sigma
THRESHOLD = 3.0
ISO_S = "'yyyy-MM-dd''T''HH:mm:ss''Z'''"


def main() -> None:
    t_env = TableEnvironment.create(EnvironmentSettings.in_streaming_mode())
    conf = t_env.get_config()
    conf.set("table.local-time-zone", "UTC")

    t_env.execute_sql(f"""
        CREATE TABLE ohlcv (
            symbol       STRING,
            `window`     STRING,
            window_start STRING,
            window_end   STRING,
            `close`      DOUBLE,
            -- nen da gom theo event time o III08; o day xep theo thu tu den. Moi (coin, khung) den dung thu tu
            -- thoi gian (cung partition Kafka), con 3 khung xen nhau lech hang phut khi du lieu thua, nen dung
            -- watermark theo window_start se coi nen 1m la tre va bo mat
            pt AS PROCTIME()
        ) WITH (
            'connector' = 'kafka',
            'topic' = 'crypto.ohlcv',
            'properties.bootstrap.servers' = '{BOOTSTRAP}',
            'properties.group.id' = 'flink-alerts',
            'scan.startup.mode' = 'earliest-offset',
            'format' = 'json',
            'json.ignore-parse-errors' = 'true'
        )
    """)

    t_env.execute_sql(f"""
        CREATE TABLE alerts (
            symbol      STRING,
            `timestamp` STRING,
            `window`    STRING,
            price       DOUBLE,
            log_return  DOUBLE,
            rolling_std DOUBLE,
            z_score     DOUBLE,
            threshold   DOUBLE,
            direction   STRING,
            message     STRING
        ) WITH (
            'connector' = 'kafka',
            'topic' = 'crypto.alerts',
            'properties.bootstrap.servers' = '{BOOTSTRAP}',
            'key.format' = 'raw',
            'key.fields' = 'symbol',
            'value.format' = 'json',
            'value.fields-include' = 'ALL'
        )
    """)

    # buoc 1: log-return so voi nen lien truoc cung coin, cung khung
    # shortcut: nen chi co khi co lenh, nen "lien truoc" co the cach nhieu khung (khung trong bi bo qua);
    # du lieu day dac (producer live) thi khoang cach nay nho, neu can chinh xac thi dien nen trong truoc
    t_env.execute_sql("""
        CREATE TEMPORARY VIEW rets AS
        SELECT symbol, `window`, window_end, `close`, pt,
               LN(`close` / LAG(`close`) OVER w) AS r
        FROM ohlcv
        WINDOW w AS (PARTITION BY symbol, `window` ORDER BY pt)
    """)

    # buoc 2: sigma cua N log-return TRUOC nen hien tai (khong tinh nen hien tai, tranh de chinh diem bat
    # thuong lam phong sigma). Flink OVER chi cho ket thuc o CURRENT ROW nen lay tong N+1 dong roi tru dong hien tai.
    t_env.execute_sql(f"""
        CREATE TEMPORARY VIEW stats AS
        SELECT symbol, `window`, window_end, `close`, r,
               COUNT(r) OVER w - 1 AS n,
               SUM(r) OVER w - r AS s,
               SUM(r * r) OVER w - r * r AS ss
        FROM rets
        WHERE r IS NOT NULL
        WINDOW w AS (PARTITION BY symbol, `window` ORDER BY pt ROWS BETWEEN {N} PRECEDING AND CURRENT ROW)
    """)

    t_env.execute_sql(f"""
        CREATE TEMPORARY VIEW scored AS
        SELECT symbol, `window`, window_end, `close`, r,
               SQRT(GREATEST((ss - s * s / n) / (n - 1), 0.0)) AS sd
        FROM stats
        WHERE n = {N}
    """)

    t_env.execute_sql(f"""
        INSERT INTO alerts
        SELECT symbol, window_end, `window`, `close`, r, sd, r / sd, {THRESHOLD},
               IF(r > 0, 'spike_up', 'drop_down'),
               CONCAT(symbol, IF(r > 0, ' tang', ' giam'), ' dot bien ',
                      IF(r > 0, '+', ''), CAST(CAST(r * 100 AS DECIMAL(10, 2)) AS STRING), '% (z = ',
                      IF(r > 0, '+', ''), CAST(CAST(r / sd AS DECIMAL(10, 2)) AS STRING), ' sigma)')
        FROM scored
        WHERE sd > 0 AND ABS(r / sd) > {THRESHOLD}
    """)


if __name__ == "__main__":
    main()
