# Performance and resources

The core uses a three-worker thread pool in `core.py`. Provider calls use two slots per provider in `providers.py`. Model configuration defaults to 300 seconds and two retries in `db.py`. Foreground provider handling uses a 60-second limit. Recovery retry pauses are 60 and 300 seconds in `recovery.py`.

Selected test durations appear in the execution matrix. Vite reported chunks above 500 kB, including approximately 556 kB and 616 kB before gzip. The build passed. jsdom reported missing canvas support.

No CPU, RAM, GPU, sustained throughput or production latency measurements were taken. No resource exhaustion was attempted. Keep current bounds until measurements justify changes.
