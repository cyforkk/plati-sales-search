"""Smoke test for local Plati search API (avoid Windows curl UTF-8 issues)."""

from __future__ import annotations

import sys

import httpx

BASE = "http://127.0.0.1:8765"


def main() -> int:
    client = httpx.Client(base_url=BASE, timeout=180.0)
    failed = 0

    def check(name: str, ok: bool, detail: str = "") -> None:
        nonlocal failed
        status = "PASS" if ok else "FAIL"
        print(f"[{status}] {name}" + (f" — {detail}" if detail else ""))
        if not ok:
            failed += 1

    r = client.get("/health")
    check("GET /health status 200", r.status_code == 200, f"code={r.status_code}")
    if r.status_code == 200:
        body = r.json()
        check("GET /health ok=true", body.get("ok") is True, str(body))

    r = client.get("/api/search", params={"q": "test", "pagesize": 3})
    check("GET /api/search status 200", r.status_code == 200, f"code={r.status_code}")
    if r.status_code == 200:
        body = r.json()
        items = body.get("items") or []
        check("search returns items", len(items) > 0, f"fetched={body.get('fetched')}")
        check("sort is numsold_desc", body.get("sort") == "numsold_desc", str(body.get("sort")))
        check(
            "scope is fetched_sample",
            body.get("scope") == "fetched_sample",
            str(body.get("scope")),
        )
        sold = [i.get("numsold") for i in items]
        known = [s for s in sold if s is not None]
        check(
            "items sorted by numsold desc",
            known == sorted(known, reverse=True),
            f"sold={sold[:5]}",
        )
        top = body.get("top")
        if items and top:
            top_sold = top.get("numsold")
            max_known = max(known) if known else None
            check(
                "top matches max numsold",
                top_sold == max_known or (max_known is None and top_sold is None),
                f"top={top_sold} max={max_known}",
            )
        else:
            check("top present", False, "missing top or items")
        r2 = client.get("/api/search", params={"q": "test", "pagesize": 3})
        if r2.status_code == 200:
            b2 = r2.json()
            check(
                "second search cache hit",
                b2.get("cached") is True,
                f"cached={b2.get('cached')} ms={b2.get('elapsed_ms')}",
            )
        else:
            check("second search cache hit", False, f"code={r2.status_code}")

    r = client.get("/api/top", params={"q": "test", "pagesize": 3})
    check("GET /api/top status 200", r.status_code == 200, f"code={r.status_code}")
    if r.status_code == 200:
        body = r.json()
        check("top key exists", "top" in body and "items" not in body, str(list(body.keys())))

    r = client.get("/api/cheapest", params={"q": "test", "pagesize": 3})
    check("GET /api/cheapest returns 410", r.status_code == 410, f"code={r.status_code}")

    r = client.get("/api/search", params={"q": "ab"})
    check("short q returns 422", r.status_code == 422, f"code={r.status_code}")

    print()
    if failed:
        print(f"Smoke test failed: {failed} check(s)")
        return 1
    print("Smoke test passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
