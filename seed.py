"""Deterministic demo fixtures. Only the FastAPI seed route writes records."""
import argparse
from datetime import date, timedelta

import httpx

SHELVES = {
    "Science fiction": [
        ("Dune", "Frank Herbert"), ("Foundation", "Isaac Asimov"),
        ("Project Hail Mary", "Andy Weir"), ("The Martian", "Andy Weir"),
        ("The Left Hand of Darkness", "Ursula K. Le Guin"), ("Kindred", "Octavia E. Butler")],
    "Fiction": [
        ("The Namesake", "Jhumpa Lahiri"), ("The Guide", "R. K. Narayan"),
        ("Beloved", "Toni Morrison"), ("A Fine Balance", "Rohinton Mistry"),
        ("The God of Small Things", "Arundhati Roy"), ("The White Tiger", "Aravind Adiga")],
    "Computing": [
        ("Clean Code", "Robert C. Martin"), ("The Pragmatic Programmer", "Andrew Hunt and David Thomas"),
        ("Designing Data-Intensive Applications", "Martin Kleppmann"), ("Python Crash Course", "Eric Matthes"),
        ("Grokking Algorithms", "Aditya Bhargava"), ("Code", "Charles Petzold")],
    "Fantasy": [
        ("The Hobbit", "J. R. R. Tolkien"), ("A Wizard of Earthsea", "Ursula K. Le Guin"),
        ("Piranesi", "Susanna Clarke"), ("The Night Circus", "Erin Morgenstern"),
        ("The Last Unicorn", "Peter S. Beagle")],
    "Classics": [
        ("Pride and Prejudice", "Jane Austen"), ("Jane Eyre", "Charlotte Brontë"),
        ("Great Expectations", "Charles Dickens"), ("Little Women", "Louisa May Alcott"),
        ("Things Fall Apart", "Chinua Achebe")],
    "Science": [
        ("Cosmos", "Carl Sagan"), ("A Brief History of Time", "Stephen Hawking"),
        ("Silent Spring", "Rachel Carson"), ("The Selfish Gene", "Richard Dawkins"),
        ("The Gene", "Siddhartha Mukherjee"), ("The Joy of x", "Steven Strogatz")],
    "Biography": [
        ("Wings of Fire", "A. P. J. Abdul Kalam and Arun Tiwari"), ("Becoming", "Michelle Obama"),
        ("Educated", "Tara Westover"), ("Long Walk to Freedom", "Nelson Mandela"),
        ("I Know Why the Caged Bird Sings", "Maya Angelou")],
    "Design": [
        ("The Design of Everyday Things", "Don Norman"), ("Don't Make Me Think", "Steve Krug"),
        ("Thinking with Type", "Ellen Lupton"), ("The Visual Display of Quantitative Information", "Edward Tufte"),
        ("A Pattern Language", "Christopher Alexander and others")],
}
NAMES = [
    "Asha Rao", "Mira Kumar", "Ravi Nair", "Ishaan Das", "Ananya Shah",
    "Tara Jain", "Zoya Ali", "Kabir Singh", "Nisha Kumar", "Aarav Roy",
    "Diya Patel", "Sana Khan", "Aditya Joshi", "Ira Menon", "Dev Mehta",
    "Kavya Sen", "Neil D'Souza", "Meera Iyer", "Arjun Bose", "Rhea Thomas",
]
DEPARTMENTS = ["Computer Science", "Electronics", "Design", "Mechanical", "Mathematics"]


def generate(today: date, days: int) -> tuple[list, list, list]:
    """Build 44 titles, 20 fictional students and 68 loans relative to launch day."""
    catalog, readers, loans = [], [], []
    for category, items in SHELVES.items():
        for title, author in items:
            i = len(catalog)
            copies = 3 if i == 0 else 1 if i in (1, 6, 12, 18) else 2 + i % 3
            catalog.append(dict(book_id=f"DEMO-B{i+1:03}", title=title, author=author,
                                category=category, total_copies=copies))
    for i, name in enumerate(NAMES):
        readers.append(dict(student_id=f"DEMO-S{i+1:03}", name=name, department=DEPARTMENTS[i%5],
                            year=1+i%4, email=f"reader{i+1:02}@example.invalid"))

    def loan(reader: int, book: int, age: int, duration: int | None = None) -> None:
        issued = today - timedelta(days=age)
        loans.append(dict(book_id=catalog[book]["book_id"], student_id=readers[reader]["student_id"],
                          issue_date=str(issued), due_date=str(issued+timedelta(days=days)),
                          status="Issued" if duration is None else "Returned",
                          returned=str(issued+timedelta(days=duration)) if duration is not None else None))

    for i in range(48):
        # Completed loans come before the open period. Some titles are intentionally unread.
        loan((i*7) % 20, 0 if i % 8 == 0 else (i*13) % 41,
             days + 28 + (47-i)*6 + i%4, 3 + i%10)
    ages = [0, 1, 2, 3, 5, 6, 7, 8, 9, 11, 12, 13]
    for i, book in enumerate([0, 0, 1, 0, 6, 8, 12, 15, 18, 20, 23, 27, 28, 29, 30, 31, 34, 36, 38, 40]):
        age = min(ages[i], days) if i < 12 else days + (i-11)*2
        loan(i, book, age)
    return catalog, readers, loans


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--demo", action="store_true", help="Use the separate demo API on port 8001")
    parser.add_argument("--append", action="store_true", help="Explicitly allow adding samples to a nonempty library")
    args = parser.parse_args()
    port = 8001 if args.demo else 8000
    try:
        with httpx.Client(base_url=f"http://127.0.0.1:{port}", timeout=30, trust_env=False) as client:
            response = client.post("/admin/seed", params={"append":args.append, "demo":args.demo})
            if response.is_error:
                raise SystemExit(response.json().get("detail", "Seeding failed"))
            print(response.json()["message"])
    except httpx.HTTPError as exc:
        raise SystemExit(f"Cannot reach the library API on port {port}: {exc}") from exc


if __name__ == "__main__":
    main()
