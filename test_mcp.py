#!/usr/bin/env python3
"""Test script to verify MCP server functionality."""
import asyncio
import json
import logging
from dotenv import load_dotenv
from src.edgar_client import EdgarClient

# Load environment variables
load_dotenv()

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

async def test_tools():
    """Test various MCP tools to see which ones work."""

    async with EdgarClient() as client:
        # Test 1: get_company_info
        logger.info("=" * 60)
        logger.info("TEST 1: get_company_info for AAPL")
        try:
            result = await client.session.call_tool(
                "get_company_info",
                arguments={"ticker": "AAPL"}
            )
            if result.content:
                content = result.content[0]
                if hasattr(content, 'text'):
                    data = json.loads(content.text)
                    logger.info(f"Success! Data: {json.dumps(data, indent=2)}")
        except Exception as e:
            logger.error(f"Error: {e}")

        # Test 2: get_cik_by_ticker
        logger.info("=" * 60)
        logger.info("TEST 2: get_cik_by_ticker for AAPL")
        cik = None
        try:
            result = await client.session.call_tool(
                "get_cik_by_ticker",
                arguments={"ticker": "AAPL"}
            )
            if result.content:
                content = result.content[0]
                if hasattr(content, 'text'):
                    data = json.loads(content.text)
                    logger.info(f"Success! Data: {json.dumps(data, indent=2)}")
                    cik = data.get("cik")
        except Exception as e:
            logger.error(f"Error: {e}")

        # Test 3: get_recent_filings with CIK
        if cik:
            logger.info("=" * 60)
            logger.info(f"TEST 3: get_recent_filings with CIK {cik}")
            try:
                result = await client.session.call_tool(
                    "get_recent_filings",
                    arguments={"cik": cik}
                )
                if result.content:
                    content = result.content[0]
                    if hasattr(content, 'text'):
                        data = json.loads(content.text)
                        logger.info(f"Success! Data keys: {data.keys()}")
                        if "filings" in data:
                            logger.info(f"Found {len(data['filings'])} filings")
                        logger.info(f"Full response: {json.dumps(data, indent=2)[:1000]}")
            except Exception as e:
                logger.error(f"Error: {e}")

if __name__ == "__main__":
    asyncio.run(test_tools())
