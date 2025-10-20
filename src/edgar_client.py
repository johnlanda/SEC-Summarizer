"""SEC Edgar MCP client for fetching company filings."""
import asyncio
import json
import logging
import os
from typing import List, Dict, Any, Optional, TYPE_CHECKING
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

if TYPE_CHECKING:
    from mcp_agent import MCPAgent

logger = logging.getLogger(__name__)


class EdgarClient:
    """Client for interacting with SEC Edgar MCP server."""

    def __init__(self, user_agent: str = None, agent: Optional['MCPAgent'] = None):
        self.session: Optional[ClientSession] = None
        self.stdio_context = None
        self.agent = agent  # Optional agent for dynamic tool selection

        # Get user agent from parameter or environment
        if user_agent is None:
            user_agent = os.getenv("SEC_EDGAR_USER_AGENT")

        if not user_agent:
            raise ValueError(
                "SEC_EDGAR_USER_AGENT is required. "
                "Please set it in your .env file (e.g., 'Your Name (email@domain.com)')"
            )

        # Use Docker to run the SEC Edgar MCP server
        self.server_params = StdioServerParameters(
            command="docker",
            args=[
                "run", "-i", "--rm",
                "-e", f"SEC_EDGAR_USER_AGENT={user_agent}",
                "stefanoamorelli/sec-edgar-mcp:latest"
            ]
        )

    async def __aenter__(self):
        """Initialize MCP client connection."""
        # Get the stdio transport context manager
        self.stdio_context = stdio_client(self.server_params)
        read_stream, write_stream = await self.stdio_context.__aenter__()

        # Create and initialize the session
        self.session = ClientSession(read_stream, write_stream)
        await self.session.__aenter__()

        # Initialize the session (required before making requests)
        await self.session.initialize()

        # List available tools
        response = await self.session.list_tools()
        logger.info(f"Available SEC Edgar MCP tools: {[tool.name for tool in response.tools]}")

        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        """Clean up MCP client connection."""
        if self.session:
            await self.session.__aexit__(exc_type, exc_val, exc_tb)
        if self.stdio_context:
            await self.stdio_context.__aexit__(exc_type, exc_val, exc_tb)

    def set_agent(self, agent: 'MCPAgent'):
        """
        Set the agent for dynamic tool selection.

        Args:
            agent: MCPAgent instance to use for tool selection
        """
        self.agent = agent
        logger.info("EdgarClient now using agent for dynamic tool selection")

    async def get_recent_filings(
        self,
        ticker: str,
        filing_types: List[str] = None,
        limit: int = 10
    ) -> List[Dict[str, Any]]:
        """
        Fetch recent filings for a company.

        Args:
            ticker: Stock ticker symbol (e.g., 'AAPL')
            filing_types: List of filing types to fetch (e.g., ['10-K', '10-Q', '8-K'])
            limit: Maximum number of filings to return

        Returns:
            List of filing dictionaries with metadata
        """
        if filing_types is None:
            filing_types = ['10-K', '10-Q', '8-K']

        # Use agent if available (dynamic tool selection)
        if self.agent:
            logger.info(f"Using agent to fetch filings for {ticker}")
            filings = await self.agent.fetch_filings_for_ticker(
                ticker=ticker,
                filing_types=filing_types,
                days=180
            )
            return filings[:limit] if filings else []

        # Fall back to direct MCP tool call (hardcoded)
        logger.info(f"Using direct MCP call to fetch filings for {ticker}")
        try:
            # Call the MCP tool to get recent filings with correct parameters
            # Note: form_type can be a single string, so we'll make multiple calls if needed
            # or just get all and filter client-side
            result = await self.session.call_tool(
                "get_recent_filings",
                arguments={
                    "identifier": ticker,  # Can be CIK, ticker, or name
                    "limit": 5,  # Start with just a few for testing
                    "days": 180  # Look back 180 days to catch quarterly filings
                    # Omit form_type to get all types, we'll filter client-side
                }
            )

            # Debug: log the raw result
            logger.debug(f"Raw result for {ticker}: {result}")

            # Parse the result
            if result.content:
                content = result.content[0]
                logger.debug(f"Content type: {type(content)}, Content: {content}")

                if hasattr(content, 'text'):
                    logger.debug(f"Content text: {content.text}")
                    response_data = json.loads(content.text)

                    # Check if the response was successful
                    if not response_data.get("success", True):
                        error_msg = response_data.get("error", "Unknown error")
                        logger.error(f"MCP tool error for {ticker}: {error_msg}")
                        return []

                    # Extract filings from the response
                    all_filings = response_data.get("filings", response_data.get("data", []))
                    logger.info(f"Retrieved {len(all_filings)} total filings for {ticker}")

                    # Filter by form types client-side
                    if filing_types and all_filings:
                        # Log a sample of form types we're seeing
                        sample_types = list(set([f.get("form_type", "unknown") for f in all_filings[:20]]))
                        logger.info(f"Sample form types found: {sample_types}")

                        filtered_filings = [
                            f for f in all_filings
                            if f.get("form_type") in filing_types or f.get("formType") in filing_types
                        ]
                        logger.info(f"Filtered {len(all_filings)} filings down to {len(filtered_filings)} for types {filing_types}")
                    else:
                        filtered_filings = all_filings

                    # Limit the results
                    return filtered_filings[:limit] if filtered_filings else []

            logger.warning(f"No content in result for {ticker}")
            return []

        except Exception as e:
            logger.error(f"Error fetching filings for {ticker}: {e}")
            return []

    async def get_filing_content(self, filing_url: str) -> str:
        """
        Fetch the full text content of a filing.

        Args:
            filing_url: URL or accession number of the filing

        Returns:
            Filing text content
        """
        # Use agent if available (dynamic tool selection)
        if self.agent:
            logger.info(f"Using agent to fetch filing content")
            task = f"Fetch the full text content of the SEC filing at: {filing_url}"
            content = await self.agent.execute_task(task, max_iterations=20)
            return content

        # Fall back to direct MCP tool call (hardcoded)
        logger.info(f"Using direct MCP call to fetch filing content")
        try:
            result = await self.session.call_tool(
                "get_filing_text",
                arguments={
                    "filing_url": filing_url
                }
            )

            if result.content:
                content = result.content[0]
                if hasattr(content, 'text'):
                    return content.text

            return ""

        except Exception as e:
            logger.error(f"Error fetching filing content from {filing_url}: {e}")
            return ""

    def create_filing_id(self, ticker: str, filing: Dict[str, Any]) -> str:
        """
        Create a unique ID for a filing.

        Args:
            ticker: Stock ticker
            filing: Filing metadata dictionary

        Returns:
            Unique filing ID
        """
        # Use accession number if available, otherwise combine ticker + date + type
        # MCP response uses snake_case field names
        accession = filing.get("accession_number", filing.get("accessionNumber", ""))
        if accession:
            return accession

        filing_date = filing.get("filing_date", filing.get("filingDate", "unknown"))
        filing_type = filing.get("form_type", filing.get("formType", "unknown"))
        return f"{ticker}_{filing_type}_{filing_date}"


async def fetch_filings_for_tickers(
    tickers: List[str],
    filing_types: List[str] = None
) -> Dict[str, List[Dict[str, Any]]]:
    """
    Fetch recent filings for multiple tickers.

    Args:
        tickers: List of stock ticker symbols
        filing_types: Types of filings to fetch

    Returns:
        Dictionary mapping ticker to list of filings
    """
    if filing_types is None:
        filing_types = ['10-K', '10-Q', '8-K']

    results = {}

    async with EdgarClient() as client:
        for ticker in tickers:
            logger.info(f"Fetching filings for {ticker}...")
            filings = await client.get_recent_filings(
                ticker=ticker,
                filing_types=filing_types,
                limit=20  # Fetch more to ensure we get new ones
            )
            results[ticker] = filings

            # Small delay to avoid rate limiting
            await asyncio.sleep(0.5)

    return results
