"""Starts a web service. With TLS_CERT_FILE and TLS_KEY_FILE it answers over HTTPS and picks up a renewed
certificate without a restart. The sandbox image uses this file too, so it imports nothing from the package."""

import os
import sys
import threading
import time
from pathlib import Path

import uvicorn


def renew(config: uvicorn.Config, cert: str, key: str, every: float = 30) -> None:
    seen = Path(cert).stat().st_mtime
    while True:
        time.sleep(every)
        try:
            changed = Path(cert).stat().st_mtime
            if changed != seen and config.ssl:
                config.ssl.load_cert_chain(cert, key)  # used from the next connection on
                seen = changed
                print('{"event": "certificate_renewed", "level": "info"}', flush=True)
        except (OSError, ValueError) as exc:  # half-written files are read again next time
            print(f'{{"event": "certificate_not_renewed", "level": "error", "error": "{type(exc).__name__}"}}', flush=True)


def main() -> None:
    app, port = sys.argv[1], int(sys.argv[2]) if len(sys.argv) > 2 else 8000
    cert, key = os.environ.get("TLS_CERT_FILE"), os.environ.get("TLS_KEY_FILE")
    config = uvicorn.Config(app, host="0.0.0.0", port=port, access_log=False, server_header=False,  # noqa: S104
                            ssl_certfile=cert, ssl_keyfile=key, timeout_graceful_shutdown=20)
    config.load()
    if cert and key:
        threading.Thread(target=renew, args=(config, cert, key), daemon=True).start()
    uvicorn.Server(config).run()


if __name__ == "__main__":
    main()
