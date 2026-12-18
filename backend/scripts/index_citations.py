"""One-off backfill for law-change alerts (spec 32): index every saved result's cited sections, then scan.

    python -m scripts.index_citations      (from backend/; running it twice is harmless)
"""
from ain import law_alerts

if __name__ == "__main__":
    print(f"indexed {law_alerts.backfill()} saved jobs; {law_alerts.scan()} new law changes")
