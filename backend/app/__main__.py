"""Local server with direct peer addresses and sanitized application logs."""

import logging

import uvicorn

if __name__ == "__main__":
    logging.basicConfig(format="%(message)s", level=logging.INFO)
    uvicorn.run(
        "app.main:app",
        host="127.0.0.1",
        port=8000,
        access_log=False,
        proxy_headers=False,
        server_header=False,
    )
