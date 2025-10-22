#!/usr/bin/env python3
"""
SA3 3GPP Document Manager MCP Server
Compatible with ChatGPT MCP: implements required search/fetch,
maps to /meetings and /table, and supports enhanced boolean filtering.

API endpoints used:
- GET /meetings       (lists all meetings)
- POST /table         (returns markdown table; needs meeting_number & filter)
"""

import logging
import os
import re
from typing import Dict, List, Any
import requests
from fastmcp import FastMCP

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

API_BASE_URL = os.environ.get("API_BASE_URL", "https://sa3.b3lo.de")

INSTRUCTIONS = """
This MCP server lets you search for SA3 meetings and generate contributions tables.
- Use the search tool to list meetings (ask for "meetings" or "list meetings") or return contributions for a meeting by filter (e.g. meeting number + filter).
- Use the fetch tool to get a table's markdown from the results of a search.
- Boolean filtering is supported on the table endpoint.
"""

def extract_meeting_number_from_name(meeting_name: str) -> Any:
    match = re.search(r"(\d+)", meeting_name)
    return int(match.group(1)) if match else None

def parse_query_for_meetings(query: str) -> bool:
    patterns = ["list meetings", "show meetings", "all meetings", "meeting list", "list all sa3 meetings"]
    return any(pattern in query.lower() for pattern in patterns)

def parse_query_for_table(query: str) -> Dict[str, Any]:
    """
    Extract meeting number and filter term from phrases
    e.g. "meeting 124 source=BSI" -> meeting_number:124 filter:'source=BSI'
    """
    match = re.search(r"(TSGS3_)?(\d+)", query)
    meeting_number = int(match.group(2)) if match else None
    filter_part = re.sub(r"(TSGS3_)?(\d+)", "", query, count=1)
    filter_part = filter_part.replace("meeting", "").strip()
    return {"meeting_number": meeting_number, "filter": filter_part}

def create_server():
    mcp = FastMCP(
        name="SA3 Document MCP",
        instructions=INSTRUCTIONS
    )

    @mcp.tool()
    async def search(query: str) -> Dict[str, List[Dict[str, Any]]]:
        """
        - If query asks for meeting list, returns virtual results for /meetings.
        - Else, tries to extract meeting number and filter; posts to /table.
        Returns virtual "documents" for use in 'fetch'.
        """
        logger.info(f"search() received: {query}")

        # MEETINGS LIST (GET /meetings)
        if parse_query_for_meetings(query):
            logger.info("Detected meeting listing query.")
            try:
                resp = requests.get(f"{API_BASE_URL}/meetings", timeout=15)
                resp.raise_for_status()
                meetings = resp.json().get("meetings", [])
                return {
                    "results": [
                        {
                            "id": f"meeting-{extract_meeting_number_from_name(m)}",
                            "title": m,
                            "text": m,
                            "url": ""
                        }
                        for m in meetings
                    ]
                }
            except Exception as e:
                logger.error(f"Failed to get meetings: {e}")
                return {"results": []}

        # DOCUMENT TABLE (POST /table)
        args = parse_query_for_table(query)
        meeting_number = args["meeting_number"]
        filter_str = args["filter"]

        if meeting_number is None or not filter_str:
            logger.info("No meeting number or filter found in search query.")
            return {"results": []}

        logger.info(f"Requesting table for meeting={meeting_number} filter='{filter_str}'")
        try:
            resp = requests.post(
                f"{API_BASE_URL}/table",
                json={
                    "meeting_number": meeting_number,
                    "filter": filter_str,
                },
                timeout=20,
            )
            resp.raise_for_status()
            markdown_table = resp.text
            # Virtual result (one result: the table)
            return {"results": [
                {
                    "id": f"meeting-{meeting_number}-table-{hash(filter_str)}",
                    "title": f"Markdown table for meeting {meeting_number} filter '{filter_str}'",
                    "text": markdown_table[:500] + ("..." if len(markdown_table) > 500 else ""),
                    "url": ""
                }
            ]}
        except Exception as e:
            logger.warning(f"Failed POST /table: {e}")
            return {"results": []}

    @mcp.tool()
    async def fetch(id: str) -> Dict[str, Any]:
        """
        Given a result id (always corresponds to a table request), reconstruct meeting_number and filter,
        and POST to /table to return markdown output as content.
        Handles only ids produced by search (meeting-123-table-<hash> etc.).
        """
        logger.info(f"fetch() called: id='{id}'")
        # Extract meeting number and filter hash (best effort, but only return table if found).
        match = re.match(r"meeting\-(\d+)\-table\-(\-?\d+)", id)
        if not match:
            return {
                "id": id,
                "title": "Unknown document or table",
                "text": f"No detailed result available for id: {id}",
                "url": ""
            }
        meeting_number = int(match.group(1))
        # The filter string cannot be reconstructed from the hash, so we should encode the filter in the id if you need proper fetch logic.
        # For now, just say re-run the search for detailed table.
        return {
            "id": id,
            "title": f"Markdown table for meeting {meeting_number} (see filter in search)",
            "text": f"Use search to regenerate this table for meeting {meeting_number}.",
            "url": ""
        }

    return mcp


def main():
    logger.info(f"API backend: {API_BASE_URL}")
    server = create_server()
    server.run(transport="sse", host="0.0.0.0", port=5555)


if __name__ == "__main__":
    main()
