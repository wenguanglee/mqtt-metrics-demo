import json
import os
import secrets
import signal
import ssl
import threading
import time
from datetime import datetime, timezone

import psutil


def main():
    duration = int(os.getenv("RUN_SECONDS", "1800"))
    mode = os.getenv("DRY_RUN", "0")
    if not 5 <= duration <= 1800 or mode not in ("0", "1"):
        raise SystemExit("RUN_SECONDS must be 5..1800 and DRY_RUN must be 0 or 1")
    dry = mode == "1"
    stop = threading.Event()
    online = threading.Event()

    def request_stop(signum, frame):
        stop.set()

    signal.signal(signal.SIGINT, request_stop)
    signal.signal(signal.SIGTERM, request_stop)
    tag = secrets.token_hex(12)
    topic = f"demo/browser-mcp/v1/{tag}/metrics"
    print(f"topic={topic} dry_run={dry} seconds={duration}", flush=True)
    client = None
    if not dry:
        import paho.mqtt.client as mqtt

        def connected(c, userdata, flags, reason, properties):
            if reason.is_failure:
                online.clear()
                print("connection refused", flush=True)
            else:
                online.set()
                print("TLS MQTT connected", flush=True)

        def disconnected(c, userdata, flags, reason, properties):
            online.clear()

        client = mqtt.Client(
            mqtt.CallbackAPIVersion.VERSION2,
            client_id="m" + tag[:20],
            protocol=mqtt.MQTTv311,
            clean_session=True,
        )
        client.tls_set_context(ssl.create_default_context())
        client.on_connect = connected
        client.on_disconnect = disconnected
        client.reconnect_delay_set(min_delay=1, max_delay=30)
        client.max_queued_messages_set(4)
        client.connect_async("broker.emqx.io", 8883, keepalive=45)
        client.loop_start()

    samples = acked = skipped = 0
    pending = []

    def collect_acks():
        nonlocal acked
        for info in pending[:]:
            if info.is_published():
                pending.remove(info)
                acked += 1

    try:
        psutil.cpu_percent(interval=None)
        start = time.monotonic()
        deadline = start + duration
        tick = start + 5
        while not stop.is_set():
            if stop.wait(max(0.0, min(tick, deadline) - time.monotonic())):
                break
            if tick > deadline or time.monotonic() >= deadline + 1:
                break
            samples += 1
            record = {
                "seq": samples,
                "ts": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                "cpu_pct": psutil.cpu_percent(interval=None),
                "memory_pct": psutil.virtual_memory().percent,
                "disk_root_pct": psutil.disk_usage("/").percent,
            }
            payload = json.dumps(record, separators=(",", ":"), allow_nan=False)
            if stop.is_set():
                break
            collect_acks()
            if dry:
                print(payload, flush=True)
            elif not online.is_set() or len(pending) >= 4:
                skipped += 1
            else:
                info = client.publish(topic, payload, qos=1, retain=False)
                if info.rc == mqtt.MQTT_ERR_SUCCESS:
                    pending.append(info)
                else:
                    skipped += 1
            tick += 5
            while tick <= time.monotonic():
                tick += 5
            if time.monotonic() >= deadline:
                break
    finally:
        if client is not None:
            try:
                end = time.monotonic() + 3
                while pending and time.monotonic() < end:
                    collect_acks()
                    if pending:
                        time.sleep(0.05)
                collect_acks()
            finally:
                client.disconnect()
                client.loop_stop()
        print(f"samples={samples} acked={acked} skipped={skipped} "
              f"unconfirmed={len(pending)}", flush=True)
    if not dry and not acked and not stop.is_set():
        raise SystemExit("No MQTT acknowledgements; check DNS, CA and TCP 8883")


if __name__ == "__main__":
    main()
