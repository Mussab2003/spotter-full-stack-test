"""Requests mostly wait on third-party services, so threads suit them better than processes.

One process also keeps one count of TomTom requests, which are limited per second.
"""

import os

bind = f"0.0.0.0:{os.environ.get('PORT', '8000')}"
worker_class = "gthread"
workers = int(os.environ.get("WEB_CONCURRENCY", "1"))
threads = int(os.environ.get("WEB_THREADS", "16"))
timeout = 120
graceful_timeout = 30
max_requests = 1000  # recycle workers now and then, at different times
max_requests_jitter = 100
worker_tmp_dir = "/dev/shm" if os.path.isdir("/dev/shm") else None  # noqa: S108 - memory, not disk
control_socket_disable = True  # unused, and the container user has no home folder to put it in
