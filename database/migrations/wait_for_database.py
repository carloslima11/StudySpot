import os
import time

from sqlalchemy import create_engine
from sqlalchemy.exc import OperationalError


def main() -> None:
    engine = create_engine(
        os.environ["DATABASE_URL"],
        connect_args={"connect_timeout": 2},
    )
    try:
        for attempt in range(60):
            try:
                with engine.connect():
                    return
            except OperationalError:
                if attempt == 59:
                    raise
                if attempt == 0:
                    print(
                        "A aguardar pela base de dados através do HAProxy...",
                        flush=True,
                    )
                time.sleep(2)
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
