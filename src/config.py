"""Configuration management for SEC filing tracker."""
import json
import os
from pathlib import Path
from typing import List, Set
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

# Project paths
PROJECT_ROOT = Path(__file__).parent.parent
CONFIG_DIR = PROJECT_ROOT / "config"
DATA_DIR = PROJECT_ROOT / "data"
REPORTS_DIR = PROJECT_ROOT / "reports"

TICKERS_FILE = CONFIG_DIR / "tickers.json"
PROCESSED_FILINGS_FILE = DATA_DIR / "processed_filings.json"


class Config:
    """Manages application configuration and state."""

    def __init__(self):
        self.anthropic_api_key = os.getenv("ANTHROPIC_API_KEY")
        if not self.anthropic_api_key:
            raise ValueError(
                "ANTHROPIC_API_KEY not found in environment. "
                "Please create a .env file with your API key."
            )

        # Ensure directories exist
        REPORTS_DIR.mkdir(exist_ok=True)

    def load_tickers(self) -> List[str]:
        """Load the list of stock tickers to track."""
        try:
            with open(TICKERS_FILE, 'r') as f:
                data = json.load(f)
                return data.get("tickers", [])
        except FileNotFoundError:
            raise FileNotFoundError(
                f"Tickers configuration not found at {TICKERS_FILE}. "
                "Please create the config/tickers.json file."
            )

    def load_processed_filings(self) -> Set[str]:
        """Load the set of already-processed filing IDs."""
        try:
            with open(PROCESSED_FILINGS_FILE, 'r') as f:
                data = json.load(f)
                return set(data.get("processed_filings", []))
        except FileNotFoundError:
            # If file doesn't exist, return empty set
            return set()

    def save_processed_filings(self, processed_filings: Set[str]) -> None:
        """Save the updated set of processed filing IDs."""
        data = {
            "processed_filings": sorted(list(processed_filings))
        }
        with open(PROCESSED_FILINGS_FILE, 'w') as f:
            json.dump(data, f, indent=2)

    def add_processed_filing(self, filing_id: str) -> None:
        """Add a single filing ID to the processed list."""
        processed = self.load_processed_filings()
        processed.add(filing_id)
        self.save_processed_filings(processed)
