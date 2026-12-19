"""Add a reproducible set of 40 demo loans through the running API."""
import argparse
from datetime import date, timedelta
import httpx


def main() -> None:
    """Refuse to mix demo loans with existing records without explicit consent."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--append", action="store_true", help="Add demo data to a nonempty register")
    args = parser.parse_args()
    titles = ["Dune", "The Hobbit", "The Namesake", "Clean Code", "The Guide",
              "Pride and Prejudice", "The Alchemist", "Foundation", "A Fine Balance", "Beloved"]
    readers = ["Asha Rao", "Mira K", "Ravi Nair", "Ishaan Das", "Ananya Shah", "Tara Jain",
               "Zoya Ali", "Kabir Singh", "Nisha Kumar", "Aarav Roy", "Diya Patel", "Sana Khan"]
    with httpx.Client(base_url="http://127.0.0.1:8000", trust_env=False) as client:
        for deleted in (False, True):
            if client.get("/issues", params={"deleted":deleted,"limit":1}).raise_for_status().json() and not args.append:
                raise SystemExit("Existing loans detected. Use --append only to deliberately mix in demo records.")
        for i in range(40):
            age = (i * 7) % 31
            idx = 0 if i % 6 == 0 else (1 if i % 7 == 0 else i % 10)
            payload = dict(student_name=readers[i%12], student_id=f"DEMO-{i%12+1:03}",
                           book_title=titles[idx], book_id=f"BK-{i+1:04}",
                           issue_date=str(date.today()-timedelta(days=age)),
                           status="Returned" if i%3 == 1 else "Issued")
            client.post("/issues", json=payload).raise_for_status()
    print("Added 40 loans. Refresh the dashboard after 12 seconds.")


if __name__ == "__main__":
    main()
