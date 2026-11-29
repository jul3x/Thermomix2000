"""Background daemon saving sensor readings periodically to SQLite.

Run from the directory containing the `thermomix` package:
    python3 -m thermomix.logger
"""
import logging
import time

from thermomix.config import DEVICES
from thermomix.measure import read_all
from thermomix.storage import (DB_PATH, LOG_INTERVAL, RETENTION_DAYS,
                               connect_writer, insert_readings, purge_old)

PURGE_INTERVAL = 3600  # seconds

logger = logging.getLogger("thermomix.logger")


def log_once(conn):
    ts = int(time.time())
    values = read_all(DEVICES)
    if values:
        insert_readings(conn, ts, values)
    logger.info("Saved %d/%d readings", len(values), len(DEVICES))


def main():
    logging.basicConfig(level=logging.INFO,
                        format="%(asctime)s %(levelname)s %(message)s")
    logger.info("Logging every %ss to %s, retention %s days",
                LOG_INTERVAL, DB_PATH, RETENTION_DAYS)
    conn = connect_writer()
    last_purge = 0.0

    while True:
        try:
            log_once(conn)
            if time.time() - last_purge > PURGE_INTERVAL:
                removed = purge_old(conn)
                last_purge = time.time()
                logger.info("Purged %d readings older than %s days",
                            removed, RETENTION_DAYS)
        except Exception:  # pylint: disable=W0718 - keep daemon alive
            logger.exception("Logging iteration failed")

        # sleep until the next interval boundary (e.g. full minute)
        time.sleep(LOG_INTERVAL - time.time() % LOG_INTERVAL)


if __name__ == "__main__":
    main()
