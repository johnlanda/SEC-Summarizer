#!/usr/bin/env python3
"""Main orchestration script for SEC Filing Tracker."""
import asyncio
import logging
from datetime import datetime
from typing import Dict, List, Any

from config import Config, REPORTS_DIR
from edgar_client import EdgarClient
from mcp_agent import MCPAgent
from report_generator import ReportGenerator

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


async def main():
    """Main execution flow using agent-driven tool selection."""
    try:
        # Initialize configuration
        logger.info("Initializing SEC Filing Tracker (Agent-Driven Architecture)...")
        config = Config()

        # Load tickers to track
        tickers = config.load_tickers()
        logger.info(f"Tracking {len(tickers)} companies: {', '.join(tickers)}")

        # Load processed filings state
        processed_filings = config.load_processed_filings()
        logger.info(f"Already processed {len(processed_filings)} filings")

        filing_types = ['10-K', '10-Q', '8-K']

        # Initialize MCP client and agent
        async with EdgarClient() as edgar_client:
            # Create agent for intelligent tool selection and analysis
            agent = MCPAgent(edgar_client.session, config.anthropic_api_key)
            await agent.initialize()

            # Display available tools discovered by the agent
            logger.info("=" * 60)
            logger.info("Available MCP Tools (Discovered by Agent):")
            for tool in agent.list_available_tools():
                logger.info(f"  - {tool['name']}: {tool['description']}")
            logger.info("=" * 60)

            # Configure EdgarClient to use agent for dynamic tool selection
            edgar_client.set_agent(agent)
            logger.info("EdgarClient configured to use agent for tool selection")

            # Process each ticker
            new_filings_by_ticker: Dict[str, List[Dict[str, Any]]] = {}

            for ticker in tickers:
                logger.info(f"Fetching filings for {ticker}...")

                # Agent dynamically selects which MCP tools to use for fetching
                filings = await edgar_client.get_recent_filings(
                    ticker=ticker,
                    filing_types=filing_types,
                    limit=20
                )

                # Filter out already-processed filings
                new_filings = []
                for filing in filings:
                    filing_id = edgar_client.create_filing_id(ticker, filing)
                    if filing_id not in processed_filings:
                        new_filings.append(filing)

                new_filings_by_ticker[ticker] = new_filings
                logger.info(f"Found {len(new_filings)} new filings for {ticker}")

                await asyncio.sleep(0.5)

            # Count total new filings
            total_new_filings = sum(len(filings) for filings in new_filings_by_ticker.values())
            logger.info(f"Total new filings to process: {total_new_filings}")

            if total_new_filings == 0:
                logger.info("No new filings found. Generating empty report...")
                report_gen = ReportGenerator(REPORTS_DIR)
                report_path = report_gen.generate_empty_report()
                logger.info(f"Report saved to: {report_path}")
                return

            # Agent performs intelligent analysis and summarization
            logger.info("Agent analyzing filings and generating summaries...")
            summarized_filings_by_ticker: Dict[str, List[Dict[str, Any]]] = {}

            for ticker, filings in new_filings_by_ticker.items():
                if not filings:
                    continue

                logger.info(f"Agent analyzing {len(filings)} filings for {ticker}...")
                summarized_filings = []

                for i, filing in enumerate(filings):
                    # Agent autonomously decides which tools to use for fetching and analysis
                    summary = await agent.get_filing_summary(ticker, filing)

                    # Add summary to filing
                    filing_with_summary = filing.copy()
                    filing_with_summary['summary'] = summary
                    summarized_filings.append(filing_with_summary)

                    # Mark as processed
                    filing_id = edgar_client.create_filing_id(ticker, filing)
                    config.add_processed_filing(filing_id)

                summarized_filings_by_ticker[ticker] = summarized_filings

            # Generate markdown report
            logger.info("Generating report...")
            report_gen = ReportGenerator(REPORTS_DIR)
            report_path = report_gen.generate_report(summarized_filings_by_ticker)

            logger.info("=" * 60)
            logger.info(f"SUCCESS! Report generated: {report_path}")
            logger.info(f"Processed {total_new_filings} new filings")
            logger.info("=" * 60)

    except Exception as e:
        logger.error(f"Error running SEC Filing Tracker: {e}", exc_info=True)
        raise


if __name__ == "__main__":
    asyncio.run(main())
