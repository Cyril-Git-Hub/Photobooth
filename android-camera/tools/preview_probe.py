"""Measure the CameraX MJPEG stream without additional Python packages.

Usage:
    python preview_probe.py "http://192.168.1.50:8765/preview.mjpg?token=..."

Frame age compensates for Android/PC clock offset using the authenticated status endpoint.
"""

from __future__ import annotations

import json
import statistics
import sys
import time
import urllib.request
from collections import deque
from urllib.parse import urlsplit, urlunsplit


def estimate_phone_clock_offset(url: str) -> tuple[float, float]:
    parts = urlsplit(url)
    status_url = urlunsplit((parts.scheme, parts.netloc, "/status", parts.query, ""))
    best: tuple[float, float] | None = None
    for _ in range(5):
        started_ms = time.time() * 1000.0
        with urllib.request.urlopen(status_url, timeout=5) as response:
            status = json.loads(response.read().decode("utf-8"))
        finished_ms = time.time() * 1000.0
        phone_ms = float(status["serverTimeUnixMs"])
        rtt_ms = finished_ms - started_ms
        offset_ms = phone_ms - (started_ms + finished_ms) / 2.0
        if best is None or rtt_ms < best[1]:
            best = (offset_ms, rtt_ms)
    if best is None:
        raise RuntimeError("Could not estimate phone clock offset")
    return best


def read_stream(url: str) -> None:
    phone_clock_offset_ms, calibration_rtt_ms = estimate_phone_clock_offset(url)
    print(
        f"Phone-PC clock offset {phone_clock_offset_ms:+.0f} ms "
        f"(best status RTT {calibration_rtt_ms:.0f} ms)",
        flush=True,
    )
    request = urllib.request.Request(url, headers={"User-Agent": "PhotoboothPreviewProbe/0.1"})
    with urllib.request.urlopen(request, timeout=10) as response:
        content_type = response.headers.get("Content-Type", "")
        boundary_text = content_type.partition("boundary=")[2].strip().strip('"')
        if not boundary_text:
            raise RuntimeError(f"Expected multipart MJPEG response, received: {content_type}")
        boundary = b"--" + boundary_text.encode("ascii")

        arrivals: deque[float] = deque()
        ages: deque[float] = deque()
        total_frames = 0
        report_after = time.monotonic() + 3.0

        while True:
            line = response.readline()
            if not line:
                raise RuntimeError("The MJPEG connection closed")
            if line.strip() != boundary:
                continue

            headers: dict[str, str] = {}
            while True:
                line = response.readline()
                if not line or line in (b"\r\n", b"\n"):
                    break
                name, separator, value = line.decode("ascii", errors="replace").partition(":")
                if separator:
                    headers[name.strip().lower()] = value.strip()

            length = int(headers.get("content-length", "0"))
            if length <= 0:
                continue
            frame = response.read(length)
            if len(frame) != length:
                raise RuntimeError("Incomplete JPEG frame received")
            response.read(2)  # CRLF after the JPEG payload.

            now_mono = time.monotonic()
            now_wall_ms = time.time() * 1000.0
            captured_at_ms = float(headers.get("x-capture-time-unix-ms", "0"))
            arrivals.append(now_mono)
            if captured_at_ms:
                ages.append(now_wall_ms + phone_clock_offset_ms - captured_at_ms)
            total_frames += 1

            while arrivals and now_mono - arrivals[0] > 5.0:
                arrivals.popleft()
            while ages and len(ages) > 100:
                ages.popleft()

            if now_mono >= report_after:
                fps = (len(arrivals) - 1) / max(arrivals[-1] - arrivals[0], 0.001)
                age_text = "clock data unavailable"
                if ages:
                    ordered = sorted(ages)
                    p95 = ordered[min(len(ordered) - 1, int(0.95 * len(ordered)))]
                    age_text = f"age median {statistics.median(ages):.0f} ms, p95 {p95:.0f} ms"
                print(f"frames={total_frames}, receive={fps:.1f} fps, {age_text}", flush=True)
                report_after = now_mono + 3.0


def main() -> int:
    if len(sys.argv) != 2:
        print(f'Usage: python {sys.argv[0]} "http://PHONE_IP:8765/preview.mjpg?token=..."')
        return 2
    try:
        read_stream(sys.argv[1])
    except KeyboardInterrupt:
        print("\nPreview measurement stopped.")
    except Exception as error:
        print(f"Preview measurement failed: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
