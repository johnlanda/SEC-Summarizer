"""MCP Agent that uses Claude to decide which tools to call."""
import asyncio
import json
import logging
from typing import Dict, List, Any, Optional
from anthropic import Anthropic, RateLimitError
from mcp import ClientSession

logger = logging.getLogger(__name__)


class MCPAgent:
    """Agent that uses Claude to interact with MCP tools intelligently."""

    def __init__(self, mcp_session: ClientSession, claude_api_key: str):
        self.mcp_session = mcp_session
        self.anthropic = Anthropic(api_key=claude_api_key)
        self.model = "claude-haiku-4-5-20251001"  # Latest Haiku 4.5 - faster, smarter, better for automation
        self.available_tools = []
        self.tool_schemas = {}

    async def initialize(self):
        """Initialize by discovering available MCP tools."""
        response = await self.mcp_session.list_tools()
        self.available_tools = response.tools

        # Create tool schemas for Claude
        self.tool_schemas = []
        for tool in self.available_tools:
            schema = {
                "name": tool.name,
                "description": tool.description or f"MCP tool: {tool.name}",
                "input_schema": tool.inputSchema if hasattr(tool, 'inputSchema') else {"type": "object", "properties": {}}
            }
            self.tool_schemas.append(schema)

        logger.info(f"Initialized agent with {len(self.tool_schemas)} MCP tools")

    def list_available_tools(self) -> List[Dict[str, str]]:
        """
        List all available MCP tools discovered by the agent.

        Returns:
            List of dicts with 'name' and 'description' for each tool
        """
        return [
            {
                "name": tool["name"],
                "description": tool["description"]
            }
            for tool in self.tool_schemas
        ]

    def describe_tool(self, tool_name: str) -> Optional[Dict[str, Any]]:
        """
        Get detailed schema for a specific tool.

        Args:
            tool_name: Name of the tool to describe

        Returns:
            Tool schema dict or None if not found
        """
        for tool in self.tool_schemas:
            if tool["name"] == tool_name:
                return tool
        return None

    async def call_mcp_tool(self, tool_name: str, arguments: Dict[str, Any]) -> str:
        """
        Directly call an MCP tool without LLM intermediation.

        Use this for simple, deterministic data fetching where you know
        exactly which tool and arguments to use.

        Args:
            tool_name: Name of the MCP tool to call
            arguments: Dictionary of arguments for the tool

        Returns:
            Tool result as a string
        """
        logger.info(f"🔧 Direct MCP call: {tool_name}")
        logger.info(f"   Arguments: {json.dumps(arguments, indent=2)}")

        try:
            result = await self.mcp_session.call_tool(tool_name, arguments=arguments)

            # Extract text from result
            result_text = ""
            if result.content:
                for content in result.content:
                    if hasattr(content, 'text'):
                        result_text += content.text

            logger.info(f"   ✓ Tool returned {len(result_text)} chars")
            return result_text

        except Exception as e:
            logger.error(f"   ✗ Error calling tool {tool_name}: {e}")
            raise

    async def execute_task(self, task: str, max_iterations: int = 5) -> Any:
        """
        Execute a task by letting Claude decide which tools to use.

        Args:
            task: Description of what to accomplish
            max_iterations: Maximum number of tool-use iterations

        Returns:
            Final response from Claude
        """
        messages = [{"role": "user", "content": task}]

        for iteration in range(max_iterations):
            logger.info(f"Agent iteration {iteration + 1}/{max_iterations}")

            # Call Claude with available tools, with retry logic for rate limits
            max_retries = 5
            for retry in range(max_retries):
                try:
                    response = self.anthropic.messages.create(
                        model=self.model,
                        max_tokens=4096,
                        tools=self.tool_schemas,
                        messages=messages
                    )
                    break  # Success, exit retry loop
                except RateLimitError as e:
                    if retry < max_retries - 1:
                        # Exponential backoff: 2^retry seconds (2s, 4s, 8s, 16s, 32s)
                        wait_time = 2 ** retry
                        logger.warning(f"⚠️  Rate limit hit, waiting {wait_time}s before retry {retry + 1}/{max_retries}")
                        await asyncio.sleep(wait_time)
                    else:
                        logger.error(f"❌ Rate limit exceeded after {max_retries} retries")
                        raise

            # Check if Claude wants to use tools
            if response.stop_reason == "end_turn":
                # Claude is done, return final response
                final_text = ""
                for block in response.content:
                    if hasattr(block, 'text'):
                        final_text += block.text
                return final_text

            elif response.stop_reason == "tool_use":
                # Claude wants to use tools
                assistant_message = {"role": "assistant", "content": response.content}
                messages.append(assistant_message)

                # Execute each tool use
                tool_results = []
                for block in response.content:
                    if block.type == "tool_use":
                        logger.info(f"🔧 Agent selected tool: {block.name}")
                        logger.info(f"   Arguments: {json.dumps(block.input, indent=2)}")

                        try:
                            # Call the MCP tool
                            result = await self.mcp_session.call_tool(
                                block.name,
                                arguments=block.input
                            )

                            # Extract result text
                            result_text = ""
                            if result.content:
                                for content in result.content:
                                    if hasattr(content, 'text'):
                                        result_text += content.text

                            tool_results.append({
                                "type": "tool_result",
                                "tool_use_id": block.id,
                                "content": result_text
                            })
                            logger.info(f"   ✓ Tool executed successfully (returned {len(result_text)} chars)")

                        except Exception as e:
                            logger.error(f"   ✗ Error executing tool {block.name}: {e}")
                            tool_results.append({
                                "type": "tool_result",
                                "tool_use_id": block.id,
                                "content": f"Error: {str(e)}",
                                "is_error": True
                            })

                # Add tool results to messages
                messages.append({"role": "user", "content": tool_results})

            else:
                # Unexpected stop reason
                logger.warning(f"Unexpected stop reason: {response.stop_reason}")
                break

        # Max iterations reached - try to extract content from tool results
        logger.warning(f"Max iterations ({max_iterations}) reached")

        # If the last message contains tool results, extract and return them directly
        if messages and len(messages) > 0:
            last_message = messages[-1]
            if isinstance(last_message, dict) and last_message.get("role") == "user":
                # Check if this is tool results
                content = last_message.get("content", [])
                if isinstance(content, list):
                    for item in content:
                        if isinstance(item, dict) and item.get("type") == "tool_result":
                            tool_content = item.get("content", "")
                            if tool_content and tool_content != "Task did not complete within iteration limit":
                                logger.info(f"Extracting tool result directly (max iterations reached)")
                                return tool_content

        # Try to get text from assistant messages
        final_text = ""
        for msg in reversed(messages):
            if isinstance(msg, dict) and msg.get("role") == "assistant":
                for block in msg.get("content", []):
                    if hasattr(block, 'text'):
                        final_text += block.text
                    elif isinstance(block, dict) and block.get("type") == "text":
                        final_text += block.get("text", "")
                if final_text:
                    break

        if final_text:
            logger.info(f"Returning partial text from conversation")
            return final_text

        logger.error("No content available - task truly incomplete")
        return "Task did not complete within iteration limit"

    async def fetch_filings_for_ticker(
        self,
        ticker: str,
        days: int = 180,
        filing_types: Optional[List[str]] = None
    ) -> List[Dict[str, Any]]:
        """
        Fetch filings for a ticker using direct MCP tool call.

        Args:
            ticker: Stock ticker
            days: Days to look back
            filing_types: Optional list of filing types to filter (if None, returns all)

        Returns:
            List of filings
        """
        # Use direct MCP call for reliable data fetching
        result_text = await self.call_mcp_tool(
            "get_recent_filings",
            {
                "identifier": ticker,
                "days": days
                # Note: Not specifying form_type to get all types
            }
        )

        try:
            # Try to parse as JSON
            data = json.loads(result_text)

            if isinstance(data, dict) and 'filings' in data:
                filings = data['filings']
            elif isinstance(data, list):
                filings = data
            else:
                logger.warning(f"Unexpected data structure from agent: {type(data)}")
                return []

            # Filter by filing types if specified
            if filing_types:
                filtered = [
                    f for f in filings
                    if f.get('form_type') in filing_types or f.get('formType') in filing_types
                ]
                logger.info(f"Found {len(filtered)} filings matching types {filing_types}")
                return filtered

            logger.info(f"Found {len(filings)} filings for {ticker}")
            return filings

        except json.JSONDecodeError:
            # Try to extract JSON from text
            try:
                start_idx = result_text.find('[')
                if start_idx < 0:
                    start_idx = result_text.find('{')
                end_idx = max(result_text.rfind(']'), result_text.rfind('}')) + 1

                if start_idx >= 0 and end_idx > start_idx:
                    json_str = result_text[start_idx:end_idx]
                    data = json.loads(json_str)

                    if isinstance(data, list):
                        return data
                    elif isinstance(data, dict) and 'filings' in data:
                        return data['filings']

            except Exception as e:
                logger.error(f"Failed to parse agent response as JSON: {e}")

            logger.warning(f"Could not extract filings from response: {result_text[:500]}")
            return []

    async def get_recent_filings(
        self,
        ticker: str,
        filing_types: List[str],
        days: int = 180
    ) -> List[Dict[str, Any]]:
        """
        Get recent filings for a ticker using direct MCP call.

        Args:
            ticker: Stock ticker
            filing_types: List of filing types to get
            days: Days to look back

        Returns:
            List of filings
        """
        # Use direct MCP call for reliable data fetching
        result_text = await self.call_mcp_tool(
            "get_recent_filings",
            {
                "identifier": ticker,
                "days": days
                # Note: Not specifying form_type to get all types, filter client-side
            }
        )
        logger.info(f"Tool result (first 500 chars): {result_text[:500]}")

        # The MCP tool returns JSON, so result_text should contain the tool's response
        # Try to parse it as JSON directly
        try:
            # The result might already be JSON from the tool
            data = json.loads(result_text)

            # Check if it's the expected structure
            if isinstance(data, dict) and 'filings' in data:
                filings = data['filings']
            elif isinstance(data, list):
                filings = data
            else:
                logger.error(f"Unexpected data structure: {type(data)}")
                logger.debug(f"Data: {data}")
                return []

            # Filter by filing types
            filtered = [
                f for f in filings
                if f.get('form_type') in filing_types or f.get('formType') in filing_types
            ]
            logger.info(f"Found {len(filtered)} filings matching types {filing_types}")
            return filtered

        except json.JSONDecodeError:
            # Maybe it's wrapped in text, try to extract JSON
            try:
                start_idx = result_text.find('{')
                end_idx = result_text.rfind('}') + 1
                if start_idx >= 0 and end_idx > start_idx:
                    json_str = result_text[start_idx:end_idx]
                    data = json.loads(json_str)

                    if isinstance(data, dict) and 'filings' in data:
                        filings = data['filings']
                        filtered = [
                            f for f in filings
                            if f.get('form_type') in filing_types or f.get('formType') in filing_types
                        ]
                        return filtered

                logger.error("Could not find valid JSON in response")
                logger.debug(f"Response was: {result_text[:1000]}")
                return []
            except Exception as e:
                logger.error(f"Error parsing filings: {e}")
                logger.debug(f"Response was: {result_text[:1000]}")
                return []

    async def get_filing_summary(
        self,
        ticker: str,
        filing: Dict[str, Any]
    ) -> str:
        """
        Get an AI-generated summary of a filing.

        Args:
            ticker: Stock ticker
            filing: Filing metadata

        Returns:
            Summary text
        """
        form_type = filing.get('form_type', filing.get('formType', 'Unknown'))
        filing_date = filing.get('filing_date', filing.get('filingDate', 'Unknown'))
        accession = filing.get('accession_number', filing.get('accessionNumber', ''))

        task = f"""Analyze this SEC filing for {ticker}:
- Filing Type: {form_type}
- Filing Date: {filing_date}
- Accession Number: {accession}

IMPORTANT: This is a real SEC filing that exists in the database. Your knowledge cutoff does not matter here - you must use the available MCP tools to fetch and analyze the actual filing content.

Steps:
1. Use get_filing_content or similar MCP tool to fetch the filing text using the accession number: {accession}
2. Analyze the content and provide a concise summary (200-300 words) covering:
   - Key highlights and main points
   - Important financial metrics or changes
   - Risks or opportunities mentioned
   - What investors should pay attention to

Do NOT refuse based on dates - these are real filings in the SEC database. Use the tools to fetch the content."""

        summary = await self.execute_task(task, max_iterations=20)
        return summary
