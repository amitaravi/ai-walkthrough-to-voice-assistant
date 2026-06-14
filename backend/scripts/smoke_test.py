#!/usr/bin/env python3
"""
Vaakya end-to-end smoke test.

Run from backend/ with the server already running:
    python -m scripts.smoke_test

Environment overrides:
    SMOKE_BASE_URL=http://localhost:8000   (default)
    SMOKE_API_KEY=vaakya-demo-key-local    (default)
    FFMPEG_BINARY=ffmpeg                   (default)

Exit code: 0 = all passed, 1 = any failure.
"""
import os
import subprocess
import sys
import time
from pathlib import Path

# Load backend/.env so FFMPEG_BINARY and other vars are available
_env_file = Path(__file__).parent.parent / ".env"
if _env_file.exists():
    try:
        from dotenv import load_dotenv
        load_dotenv(_env_file)
    except ImportError:
        pass  # dotenv not installed — env vars must be set manually

BASE_DIR = Path(__file__).parent.parent          # backend/
FIXTURE  = BASE_DIR / "tests" / "fixtures" / "smoke_test.mp4"
BASE_URL = os.getenv("SMOKE_BASE_URL", "http://localhost:8000")
API_KEY  = os.getenv("SMOKE_API_KEY",  "vaakya-demo-key-local")
HEADERS  = {"X-API-Key": API_KEY}

POLL_INTERVAL_S = 5
POLL_TIMEOUT_S  = 180

_results: list[tuple[str, bool, float, str]] = []
_failed  = False


# ── Step runner ───────────────────────────────────────────────────────────────

def step(label: str, fn):
    """Run fn(); print PASS/FAIL with timing; return fn()'s return value or None."""
    global _failed
    t0 = time.monotonic()
    try:
        ret = fn()
        elapsed = time.monotonic() - t0
        detail = f" — {ret}" if ret and isinstance(ret, str) else ""
        print(f"  [PASS] {label}  ({elapsed:.2f}s){detail}")
        _results.append((label, True, elapsed, ret or ""))
        return ret
    except Exception as exc:
        elapsed = time.monotonic() - t0
        print(f"  [FAIL] {label}  ({elapsed:.2f}s) — {exc}")
        _results.append((label, False, elapsed, str(exc)))
        _failed = True
        return None


# ── Individual checks ─────────────────────────────────────────────────────────

def make_fixture():
    """Create a 10-second synthetic MP4 using FFmpeg if it doesn't exist."""
    FIXTURE.parent.mkdir(parents=True, exist_ok=True)
    if FIXTURE.exists():
        size_kb = FIXTURE.stat().st_size // 1024
        return f"existing fixture ({size_kb} KB)"
    ffmpeg = os.getenv("FFMPEG_BINARY", "ffmpeg")
    subprocess.run(
        [ffmpeg, "-y",
         "-f", "lavfi", "-i", "color=c=blue:s=320x240:d=10",
         "-f", "lavfi", "-i", "sine=frequency=440:d=10",
         "-shortest", str(FIXTURE)],
        check=True,
        capture_output=True,
    )
    size_kb = FIXTURE.stat().st_size // 1024
    return f"created synthetic video ({size_kb} KB)"


def health_check(client):
    r = client.get("/health")
    r.raise_for_status()
    data = r.json()
    return f"env={data['env']}  llm={data['llm_provider']}"


def discover_org(client) -> str:
    r = client.get("/orgs", headers=HEADERS)
    r.raise_for_status()
    orgs = r.json()
    if not orgs:
        raise RuntimeError("No orgs found — run: python -m scripts.seed")
    return orgs[0]["id"]


def create_app(client, org_id: str) -> str:
    r = client.post(
        f"/orgs/{org_id}/apps",
        json={"name": f"Smoke-{int(time.time())}", "platform": "android"},
        headers=HEADERS,
    )
    r.raise_for_status()
    return r.json()["id"]


def upload_video(client, app_id: str) -> str:
    with open(FIXTURE, "rb") as f:
        r = client.post(
            f"/apps/{app_id}/videos/upload",
            headers=HEADERS,
            files={"video_file": ("smoke_test.mp4", f, "video/mp4")},
        )
    r.raise_for_status()
    return r.json()["video_id"]


def poll_pipeline(client, app_id: str, video_id: str) -> str:
    deadline = time.monotonic() + POLL_TIMEOUT_S
    while True:
        r = client.get(f"/apps/{app_id}/videos/{video_id}/status", headers=HEADERS)
        r.raise_for_status()
        data = r.json()
        status = data["status"]
        if status == "completed":
            return f"steps={data.get('step_count', '?')}"
        if status == "failed":
            raise RuntimeError(data.get("error_message", "Pipeline failed"))
        if time.monotonic() > deadline:
            raise RuntimeError(f"Timed out after {POLL_TIMEOUT_S}s (status={status})")
        time.sleep(POLL_INTERVAL_S)


def run_query(client, app_id: str, query_text: str) -> str:
    r = client.post(
        f"/apps/{app_id}/query/text",
        json={"query": query_text, "language": "en"},
        headers=HEADERS,
    )
    r.raise_for_status()
    data = r.json()
    if not data.get("response_text"):
        raise RuntimeError("response_text is empty")
    n = len(data.get("steps_matched", []))
    ms = data.get("latency_ms", 0)
    return f"steps_matched={n}  latency={ms}ms"


def check_analytics(client, app_id: str) -> str:
    r = client.get(f"/apps/{app_id}/analytics/overview", headers=HEADERS)
    r.raise_for_status()
    data = r.json()
    return (
        f"total_queries={data['total_queries']}"
        f"  kb_entries={data['kb_entry_count']}"
    )


# ── Main ──────────────────────────────────────────────────────────────────────

def main() -> None:
    try:
        import httpx
    except ImportError:
        print("ERROR: httpx not installed — run: pip install httpx")
        sys.exit(1)

    total_t0 = time.monotonic()
    print(f"\nVaakya Smoke Test  =>  {BASE_URL}")
    print("=" * 55)

    # Step 1: Fixture
    step("Create test fixture video", make_fixture)
    if not FIXTURE.exists():
        print("\nAbort: fixture video missing and could not be created.")
        sys.exit(1)

    with httpx.Client(base_url=BASE_URL, timeout=30.0) as client:

        # Step 2: Health
        step("Backend health check", lambda: health_check(client))

        # Step 3: Org discovery
        org_id: str = ""
        def _get_org():
            nonlocal org_id
            org_id = discover_org(client)
            return f"org_id={org_id[:8]}…"
        step("Discover seed org", _get_org)
        if not org_id:
            print("\nAbort: no org. Run: python -m scripts.seed")
            sys.exit(1)

        # Step 4: Create app
        app_id: str = ""
        def _create_app():
            nonlocal app_id
            app_id = create_app(client, org_id)
            return f"app_id={app_id[:8]}…"
        step("Create smoke test app", _create_app)
        if not app_id:
            sys.exit(1)

        # Step 5: Upload video
        video_id: str = ""
        def _upload():
            nonlocal video_id
            video_id = upload_video(client, app_id)
            return f"video_id={video_id[:8]}…"
        step("Upload test video", _upload)
        if not video_id:
            sys.exit(1)

        # Step 6: Poll pipeline
        step(
            f"Pipeline completes (polling every {POLL_INTERVAL_S}s, timeout {POLL_TIMEOUT_S}s)",
            lambda: poll_pipeline(client, app_id, video_id),
        )

        # Steps 7–9: Three queries
        QUERIES = [
            "How do I pay my Airtel bill?",
            "Where do I tap to start the payment?",
            "What happens after I confirm payment?",
        ]
        for q in QUERIES:
            step(f"Query: '{q}'", lambda q=q: run_query(client, app_id, q))

        # Step 10: Analytics
        step("Analytics overview populated", lambda: check_analytics(client, app_id))

    # ── Summary ───────────────────────────────────────────────────────────────
    total_elapsed = time.monotonic() - total_t0
    passed = sum(1 for _, ok, _, _ in _results if ok)
    total  = len(_results)
    print(f"\n{'-' * 55}")
    if not _failed:
        print(f"PASS  All {total} checks passed in {total_elapsed:.1f}s")
    else:
        failed = total - passed
        print(f"FAIL  {failed}/{total} checks FAILED  (total {total_elapsed:.1f}s)")
        print("\nFailed steps:")
        for label, ok, _, detail in _results:
            if not ok:
                print(f"  • {label}: {detail}")
    print()
    sys.exit(1 if _failed else 0)


if __name__ == "__main__":
    main()
