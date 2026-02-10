import argparse
from flask import Flask
from dotenv import load_dotenv

from app import create_app
from app.services.scheduler import seed_demo

# Load environment variables from .env if present
load_dotenv()

parser = argparse.ArgumentParser(description="Start the social media aggregator.")
parser.add_argument(
    "--seed",
    action="store_true",
    help="Force re-seeding demo posts into the database."
)
parser.add_argument(
    "--once",
    action="store_true",
    help="Run a single scrape cycle on startup (useful for testing)."
)
args = parser.parse_args()

# Create the Flask app and (optionally) seed demo data or run one scrape
app = create_app()

if args.seed:
    with app.app_context():
        seed_demo()

if args.once:
    with app.app_context():
        from app.services.scheduler import _scrape_once
        _scrape_once(app)

if __name__ == "__main__":
    print("Starting Social Media RSS Aggregator...")
    print("Access the application at: http://localhost:7777")
    # Do not override the asyncio event loop policy on Windows.  Playwright
    # requires the default Proactor loop to spawn subprocesses.  If you see
    # "unclosed transport" warnings on shutdown, you can ignore them or
    # add explicit cleanup inside the scraper.
    app.run(
        debug=True,
        host='127.0.0.1',
        port=7777,
        use_reloader=False,
    )