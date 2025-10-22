import logging
import os
import requests
from fastmcp import FastMCP

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

API_BASE_URL = os.environ.get("API_BASE_URL", "http://sa3.b3lo.de")

INSTRUCTIONS = """
This MCP server exposes document, meeting, and table tools.
Use 'meetings' to get all SA3 meetings, 'table' for table generation, and 'search'/'fetch' as required by standards.
"""

def create_server():
    mcp = FastMCP(name="SA3 MCP", instructions=INSTRUCTIONS)

    @mcp.tool(description="""
Standard document search tool for ChatGPT compatibility.
This tool is a placeholder in this implementation and does not query any database.
Always returns one dummy document.
""")
    async def search(query: str):
        return {
            "results": [
                {
                    "id": "dummy-search-id",
                    "title": "Dummy Document",
                    "text": "This is a dummy document result. No search performed.",
                    "url": "https://example.org/dummy"
                }
            ]
        }

    @mcp.tool(description="""
Standard fetch tool for ChatGPT compatibility.
This tool is a placeholder in this implementation and always returns a dummy document for any id.
""")
    async def fetch(id: str):
        return {
            "id": id,
            "title": "Dummy Document (fetch)",
            "text": f"Full content of dummy document with id {id}. No actual fetch performed.",
            "url": "https://example.org/dummy"
        }

    @mcp.tool(
        description="""
Generate a markdown table of filtered 3GPP SA3 meeting documents.
Usage: Provide a meeting number (e.g., 124) and a filter using the advanced SA3 filter syntax.
Enhanced Boolean Filtering Examples:
• Simple: title=SCAS,Nokia agenda_desc="Security Assurance"
• Boolean AND: title=SCAS & source=Nokia
• Complex: title="Machine Learning" | agenda_desc="Network Slicing" & source=Nokia
• agenda=1,2,3
• type=CR,LS,discussion
• release=Rel-18,Rel-19
Boolean Operators:
• & (AND): title=SCAS & source=Nokia
• | (OR): title=SCAS | agenda_desc="Security Assurance"
• ~ (NOT): source=~Femto
Filters cannot use brackets. Be redundant, if necessary and write out all the statements.
Filter keywords after the = are case insensitive.
e.g. not possible: (title=SCAS | title=FEMTO) & source=bsi
should be: title=SCAS & source=bsi | title=FEMTO & source=bsi
Sends your filter to the backend and returns a markdown table as plain text.
""")
    async def table(meeting_number: int, filter: str):
        try:
            logger.info(f"POST /table meeting_number={meeting_number}, filter='{filter}'")
            resp = requests.post(
                f"{API_BASE_URL}/table",
                json={
                    "meeting_number": meeting_number,
                    "filter": filter
                },
                timeout=30,
            )
            resp.raise_for_status()
            return {"table": resp.text}
        except Exception as e:
            logger.error(f"Error in table tool: {e}")
            return {"table": f"Error: {e}"}

    @mcp.tool(
        description="""
List all available 3GPP SA3 meetings.

Returns meeting names and numbers from the backend API (GET /meetings).
Use the returned meeting name/number for subsequent filters and table queries.

Example usage:
• "Show me all SA3 meetings"
• "List available meetings"
""")
    async def meetings():
        try:
            logger.info("GET /meetings")
            resp = requests.get(f"{API_BASE_URL}/meetings", timeout=10)
            resp.raise_for_status()
            meetings = resp.json().get("meetings", [])
            return {"meetings": meetings}
        except Exception as e:
            logger.error(f"Error in meetings tool: {e}")
            return {"meetings": [], "error": str(e)}

    return mcp

def main():
    logger.info("Starting SA3 MCP")
    server = create_server()
    server.run(transport="http", host="0.0.0.0", port=5555)

if __name__ == "__main__":
    main()
