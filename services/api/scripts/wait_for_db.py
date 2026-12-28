import os
import sys
import time

import psycopg

url = os.environ["DATABASE_URL"].replace("postgresql+psycopg://", "postgresql://")
deadline = time.time() + 60
while True:
    try:
        with psycopg.connect(url, connect_timeout=3) as conn:
            conn.execute("SELECT 1")
        print("database reachable")
        sys.exit(0)
    except Exception as exc:
        if time.time() > deadline:
            print(f"database not reachable after 60 s: {exc}", file=sys.stderr)
            sys.exit(1)
        time.sleep(2)
