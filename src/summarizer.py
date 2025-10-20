"""Filing summarization using Claude API."""
import logging
from typing import Dict, Any
from anthropic import Anthropic

logger = logging.getLogger(__name__)


class FilingSummarizer:
    """Generates summaries of SEC filings using Claude."""

    def __init__(self, api_key: str):
        self.client = Anthropic(api_key=api_key)
        self.model = "claude-3-5-sonnet-20241022"

    def summarize_filing(
        self,
        ticker: str,
        filing: Dict[str, Any],
        filing_content: str = None
    ) -> str:
        """
        Generate a summary of an SEC filing.

        Args:
            ticker: Stock ticker symbol
            filing: Filing metadata dictionary
            filing_content: Optional full text of the filing

        Returns:
            Markdown-formatted summary
        """
        # MCP response uses snake_case field names
        filing_type = filing.get("form_type", filing.get("formType", "Unknown"))
        filing_date = filing.get("filing_date", filing.get("filingDate", "Unknown"))
        filing_url = filing.get("document_url", filing.get("documentUrl", filing.get("filing_url", "")))

        # Create a prompt for Claude to summarize the filing
        if filing_content and len(filing_content) > 500:
            # If we have the full content, ask for detailed analysis
            prompt = self._create_detailed_summary_prompt(
                ticker, filing_type, filing_date, filing_content
            )
            max_tokens = 2000
        else:
            # If we only have metadata, create a brief summary
            prompt = self._create_metadata_summary_prompt(
                ticker, filing_type, filing_date, filing
            )
            max_tokens = 500

        try:
            logger.info(f"Generating summary for {ticker} {filing_type} from {filing_date}")

            response = self.client.messages.create(
                model=self.model,
                max_tokens=max_tokens,
                messages=[
                    {
                        "role": "user",
                        "content": prompt
                    }
                ]
            )

            summary = response.content[0].text

            # Add filing URL to summary
            if filing_url:
                summary += f"\n\n[View Full Filing]({filing_url})"

            return summary

        except Exception as e:
            logger.error(f"Error generating summary for {ticker} {filing_type}: {e}")
            return f"**Error generating summary**: {str(e)}"

    def _create_detailed_summary_prompt(
        self,
        ticker: str,
        filing_type: str,
        filing_date: str,
        content: str
    ) -> str:
        """Create prompt for detailed filing summary."""
        # Truncate content if too long (Claude has context limits)
        max_content_length = 50000  # characters
        if len(content) > max_content_length:
            content = content[:max_content_length] + "\n\n[Content truncated...]"

        return f"""Analyze this {filing_type} filing for {ticker} dated {filing_date} and provide a concise summary.

Filing Content:
{content}

Please provide:
1. **Key Highlights**: 2-3 most important points
2. **Financial Metrics**: Any significant numbers or changes (revenue, profit, etc.)
3. **Risks & Opportunities**: Notable risks mentioned or opportunities identified
4. **Action Items**: Anything investors should pay attention to

Keep the summary concise (under 300 words) and focused on actionable insights."""

    def _create_metadata_summary_prompt(
        self,
        ticker: str,
        filing_type: str,
        filing_date: str,
        filing: Dict[str, Any]
    ) -> str:
        """Create prompt for metadata-based summary."""
        description = filing.get("description", "No description available")

        return f"""Provide a brief overview of this SEC filing based on its metadata:

Company: {ticker}
Filing Type: {filing_type}
Filing Date: {filing_date}
Description: {description}

Explain in 2-3 sentences:
1. What this type of filing typically contains
2. Why it might be important for investors to review
3. What key information investors should look for in this filing"""

    def summarize_multiple_filings(
        self,
        ticker: str,
        filings: list[Dict[str, Any]]
    ) -> list[Dict[str, Any]]:
        """
        Summarize multiple filings for a ticker.

        Args:
            ticker: Stock ticker
            filings: List of filing dictionaries

        Returns:
            List of filings with added 'summary' field
        """
        summarized_filings = []

        for filing in filings:
            # Generate summary (without full content for now)
            summary = self.summarize_filing(ticker, filing)

            # Add summary to filing dict
            filing_with_summary = filing.copy()
            filing_with_summary['summary'] = summary

            summarized_filings.append(filing_with_summary)

        return summarized_filings
