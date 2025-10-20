# SEC Filing Tracker Agent

An AI-powered Python agent that automatically tracks and summarizes SEC filings (10-K, 10-Q, 8-K) for companies you care about. The agent uses the SEC Edgar MCP server to fetch filings and Claude AI to generate concise summaries.

## Features

- 📊 Track multiple companies via configurable ticker list
- 🔍 Fetches 10-K, 10-Q, and 8-K filings from SEC Edgar
- 🤖 AI-powered summaries using Claude
- 📝 Generates organized Markdown reports by company
- ✅ State tracking to avoid re-processing filings
- 🚀 Manual invocation for testing and on-demand use

## Project Structure

```
rob-bot/
├── config/
│   └── tickers.json              # List of stock tickers to track
├── data/
│   └── processed_filings.json    # Tracks already-processed filings
├── reports/
│   └── YYYY-MM-DD_filing_report.md  # Generated reports
├── src/
│   ├── config.py                 # Configuration management
│   ├── edgar_client.py           # SEC Edgar MCP integration
│   ├── summarizer.py             # Claude AI summarization
│   ├── report_generator.py       # Markdown report generation
│   └── main.py                   # Main orchestration script
├── .env                          # API keys (create from template)
├── requirements.txt
└── README.md
```

## Setup

### 1. Install Dependencies

Create a virtual environment and install required packages:

```bash
# Create virtual environment
python3 -m venv venv

# Activate virtual environment
source venv/bin/activate  # On macOS/Linux
# or
venv\Scripts\activate     # On Windows

# Install dependencies
pip install -r requirements.txt
```

### 2. Set Up Docker

The SEC Edgar MCP server runs in Docker. Make sure Docker is installed and running:

```bash
# Install Docker if not already installed
# Download from: https://www.docker.com/products/docker-desktop

# Verify Docker is running
docker --version

# Pull the SEC Edgar MCP Docker image
docker pull stefanoamorelli/sec-edgar-mcp:latest
```

**Note:** The MCP server will be launched automatically by the Python script via Docker.

### 3. Configure API Keys and User Agent

Create a `.env` file from the template:

```bash
cp .env.template .env
```

Edit `.env` and add your credentials:

```
ANTHROPIC_API_KEY=your_actual_api_key_here
SEC_EDGAR_USER_AGENT=Your Name (email@domain.com)
```

**Important:**
- Get your Anthropic API key from: https://console.anthropic.com/
- The SEC requires a user agent string to identify who is making requests. Use your real name and email.

### 4. Configure Tickers

Edit `config/tickers.json` to add the stock tickers you want to track:

```json
{
  "tickers": [
    "AAPL",
    "MSFT",
    "GOOGL",
    "AMZN",
    "TSLA"
  ]
}
```

## Usage

### Running the Agent

Execute the main script to fetch and summarize new filings:

```bash
python src/main.py
```

### What Happens

1. **Loads Configuration**: Reads your ticker list and processed filings state
2. **Fetches Filings**: Queries SEC Edgar for recent 10-K, 10-Q, and 8-K filings
3. **Filters New Filings**: Only processes filings you haven't seen before
4. **Generates Summaries**: Uses Claude AI to create concise summaries
5. **Creates Report**: Generates a Markdown report organized by company
6. **Updates State**: Marks filings as processed to avoid duplicates

### Output

Reports are saved in the `reports/` directory with the format:

```
reports/2025-10-19_filing_report.md
```

Each report includes:
- Table of contents by company
- Summaries organized by ticker
- Filing type, date, and key highlights
- Links to full filings

## Example Report Structure

```markdown
# SEC Filing Report
**Generated:** 2025-10-19 15:30:00

**Total New Filings:** 5

## Table of Contents
- [AAPL](#aapl) (2 filings)
- [TSLA](#tsla) (3 filings)

---

## AAPL

### 10-Q - 2025-10-15

**Key Highlights:**
- Revenue increased 8% year-over-year
- iPhone sales strong in emerging markets
- New product launches planned for Q4

**Financial Metrics:**
- Revenue: $89.5B
- Net Income: $23.1B

[View Full Filing](https://www.sec.gov/...)

---
```

## State Management

The agent tracks which filings have been processed in `data/processed_filings.json`. This ensures:

- No duplicate processing
- Only new filings are summarized
- Efficient API usage

To reset and reprocess all filings, simply delete or clear this file:

```bash
echo '{"processed_filings": []}' > data/processed_filings.json
```

## Customization

### Change Filing Types

Edit `src/main.py` to modify which filing types are tracked:

```python
filing_types = ['10-K', '10-Q', '8-K']  # Add or remove types
```

### Adjust Summary Detail

Modify `src/summarizer.py` to customize summary prompts and detail level.

### Report Format

Edit `src/report_generator.py` to change the Markdown report structure.

## Troubleshooting

### Docker Issues

If you get Docker-related errors:

```bash
# Make sure Docker is running
docker ps

# Pull the latest SEC Edgar MCP image
docker pull stefanoamorelli/sec-edgar-mcp:latest

# Test the Docker image manually
docker run -i --rm -e "SEC_EDGAR_USER_AGENT=Test (test@test.com)" stefanoamorelli/sec-edgar-mcp:latest
```

### API Key or User Agent Issues

Ensure your `.env` file exists and contains valid credentials:

```bash
cat .env
# Should show:
# ANTHROPIC_API_KEY=sk-ant-...
# SEC_EDGAR_USER_AGENT=Your Name (email@domain.com)
```

### No Filings Found

This can happen if:
- The tickers are invalid or misspelled
- All recent filings have already been processed
- SEC Edgar API is temporarily unavailable

Check the logs for details.

## Future Enhancements

Potential features to add:

- [ ] Email delivery of reports
- [ ] Scheduled execution (cron/launchd)
- [ ] Web dashboard for viewing reports
- [ ] Filtering by specific keywords or topics
- [ ] More detailed financial metric extraction
- [ ] Support for additional filing types

## License

MIT

## Contributing

Contributions welcome! Please open an issue or submit a pull request.
