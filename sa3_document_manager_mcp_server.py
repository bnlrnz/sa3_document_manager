#!/usr/bin/env python3
"""
3GPP SA3 Document Manager - MCP Server for ChatGPT
Uses FastMCP library with SSE transport for ChatGPT Deep Research integration.

Author: SA3 Delegate Helper  
Version: 4.0 - FastMCP with SSE Transport (ChatGPT Compatible)
"""

import logging
import os
import re
from typing import Dict, List, Any
from fastmcp import FastMCP
import requests

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Configuration
API_BASE_URL = os.environ.get("API_BASE_URL", "http://sa3.b3lo.de")

# Server instructions
server_instructions = """
This MCP server provides search and document retrieval capabilities 
for 3GPP SA3 meeting documents. Use the search tool to find relevant 
documents based on keywords, companies, or agenda items, then use 
the fetch tool to retrieve complete document details with citations.
"""


def parse_search_query(query: str) -> dict:
    """
    Parse natural language search query into components.
    
    Extracts:
    - Meeting number (meeting:124 or "meeting 124")
    - Keywords for title search
    - Company names
    - Agenda items
    """
    filters = {
        "meeting": None,
        "keywords": [],
        "companies": [],
        "agenda": []
    }
    
    # Extract meeting number
    meeting_match = re.search(r'meeting:?\s*(\d+)', query, re.IGNORECASE)
    if meeting_match:
        filters["meeting"] = int(meeting_match.group(1))
        query = re.sub(r'meeting:?\s*\d+', '', query, flags=re.IGNORECASE)
    
    # Known companies to extract
    companies = ['Nokia', 'Huawei', 'Ericsson', 'BSI', 'Qualcomm', 'Samsung', 
                 'Apple', 'ZTE', 'Intel', 'Lenovo', 'OPPO', 'vivo', 'Xiaomi']
    for company in companies:
        if company.lower() in query.lower():
            filters["companies"].append(company)
            query = query.replace(company, '').replace(company.lower(), '')
    
    # Extract agenda items (format: X.Y or just X)
    agenda_matches = re.findall(r'\b\d+\.\d+\b|\bagenda\s+(\d+)\b', query, re.IGNORECASE)
    filters["agenda"] = [str(match) if match else str(match) for match in agenda_matches if match]
    
    # Remaining words as keywords
    keywords = [word.strip() for word in query.split() if len(word.strip()) > 2]
    filters["keywords"] = [kw for kw in keywords if kw.lower() not in 
                          ['from', 'the', 'and', 'for', 'with', 'about', 'documents']]
    
    return filters


def create_server():
    """Create and configure the MCP server with search and fetch tools."""
    
    # Initialize the FastMCP server
    mcp = FastMCP(
        name="3GPP SA3 Document Manager",
        instructions=server_instructions
    )
    
    @mcp.tool()
    async def search(query: str) -> Dict[str, List[Dict[str, Any]]]:
        """
        Search for 3GPP SA3 documents based on natural language query.
        
        This tool searches through 3GPP SA3 meeting documents to find relevant
        technical contributions. Returns a list of matching documents with 
        basic information. Use the fetch tool to get complete document content.
        
        Args:
            query: Natural language search query. Can include:
                - Keywords (e.g., "SCAS", "security", "authentication")
                - Company names (e.g., "Nokia", "Huawei", "BSI")
                - Meeting numbers (e.g., "meeting 124" or "meeting:124")
                - Agenda items (e.g., "agenda 6.1" or just "6.1")
                
        Examples:
            - "SCAS documents from Nokia"
            - "security authentication meeting 124"
            - "agenda 6.1 specifications"
            - "Huawei contributions about network slicing"
        
        Returns:
            Dictionary with 'results' key containing list of matching documents.
            Each result includes id (TDoc number), title, text snippet, and URL.
        """
        if not query or not query.strip():
            return {"results": []}
        
        logger.info(f"Search query: {query}")
        
        # Parse the query
        parsed = parse_search_query(query)
        logger.info(f"Parsed query: {parsed}")
        
        # Get meeting number (default to latest if not specified)
        meeting_number = parsed["meeting"]
        if not meeting_number:
            try:
                meetings_resp = requests.get(
                    f"{API_BASE_URL}/meetings", 
                    params={"limit": 1}, 
                    timeout=10
                )
                if meetings_resp.ok:
                    meetings = meetings_resp.json().get("meetings", [])
                    if meetings:
                        # Extract number from meeting name (e.g., TSGS3_124_Wuhan -> 124)
                        match = re.search(r'TSGS3_(\d+)', meetings[0])
                        if match:
                            meeting_number = int(match.group(1))
            except Exception as e:
                logger.error(f"Error getting latest meeting: {e}")
                meeting_number = 124  # Fallback
        
        logger.info(f"Using meeting: {meeting_number}")
        
        # Build filter expression
        filter_parts = []
        
        if parsed["keywords"]:
            keywords_str = ",".join(f'"{kw}"' if ' ' in kw else kw for kw in parsed["keywords"])
            filter_parts.append(f"title={keywords_str}")
        
        if parsed["companies"]:
            filter_parts.append(f"source={','.join(parsed['companies'])}")
        
        if parsed["agenda"]:
            filter_parts.append(f"agenda={','.join(parsed['agenda'])}")
        
        filter_expr = " & ".join(filter_parts) if filter_parts else ""
        
        logger.info(f"Filter expression: '{filter_expr}'")
        
        # Call backend API
        try:
            api_response = requests.post(
                f"{API_BASE_URL}/filter_preview",
                json={
                    "meeting_number": meeting_number,
                    "filter": filter_expr
                },
                timeout=30
            )
            
            if api_response.ok:
                docs = api_response.json().get("documents", [])
                logger.info(f"Found {len(docs)} documents")
                
                # Format results for ChatGPT
                results = []
                for doc in docs[:20]:  # Limit to 20 results
                    tdoc = doc.get("TDoc", "")
                    title = doc.get("Title", "Untitled")
                    source = doc.get("Source", "")
                    
                    # Create snippet
                    snippet = f"{title[:150]}..." if len(title) > 150 else title
                    if source:
                        snippet = f"[{source}] {snippet}"
                    
                    results.append({
                        "id": tdoc,
                        "title": f"{tdoc}: {title}",
                        "text": snippet,
                        "url": f"https://sa3.b3lo.de/document/{tdoc}"
                    })
                
                return {"results": results}
            else:
                logger.error(f"API error: {api_response.status_code}")
                return {"results": []}
        
        except Exception as e:
            logger.error(f"Error calling API: {e}")
            return {"results": []}
    
    @mcp.tool()
    async def fetch(id: str) -> Dict[str, Any]:
        """
        Retrieve complete document content by TDoc ID for detailed 
        analysis and citation.
        
        This tool fetches the full document details from the SA3 database.
        Use this after finding relevant documents with the search tool to 
        get complete information for analysis and proper citation.
        
        Args:
            id: TDoc number (e.g., "S3-253111")
        
        Returns:
            Complete document with id, title, full text content, URL, and metadata
            including source company, agenda item, specification, etc.
        
        Raises:
            ValueError: If the specified document ID is not found
        """
        if not id:
            raise ValueError("Document ID (TDoc) is required")
        
        logger.info(f"Fetching document: {id}")
        
        # Call backend API
        try:
            api_response = requests.get(
                f"{API_BASE_URL}/document/{id}",
                timeout=30
            )
            
            if api_response.ok:
                doc = api_response.json()
                
                # Format full document text
                text_parts = [
                    f"TDoc: {id}",
                    f"Title: {doc.get('Title', 'N/A')}",
                    f"Source: {doc.get('Source', 'N/A')}",
                    f"Agenda Item: {doc.get('Agenda item', 'N/A')}",
                    f"Type: {doc.get('Type', 'N/A')}",
                    f"Specification: {doc.get('Spec', 'N/A')}",
                    f"Release: {doc.get('Release', 'N/A')}"
                ]
                
                if doc.get('Agenda item description'):
                    text_parts.append(f"Agenda Description: {doc.get('Agenda item description')}")
                
                if doc.get('Related WIs'):
                    text_parts.append(f"Related Work Items: {doc.get('Related WIs')}")
                
                text_parts.append(f"\nFull document available at: https://sa3.b3lo.de/document/{id}")
                
                result = {
                    "id": id,
                    "title": f"{id}: {doc.get('Title', 'Untitled')}",
                    "text": "\n".join(text_parts),
                    "url": f"https://sa3.b3lo.de/document/{id}",
                    "metadata": {
                        "source": doc.get("Source"),
                        "type": doc.get("Type"),
                        "agenda": doc.get("Agenda item"),
                        "spec": doc.get("Spec"),
                        "release": doc.get("Release")
                    }
                }
                
                logger.info(f"Fetched document: {id}")
                return result
            else:
                logger.error(f"Document not found: {id}")
                raise ValueError(f"Document {id} not found")
        
        except requests.RequestException as e:
            logger.error(f"Error fetching document: {e}")
            raise ValueError(f"Error fetching document {id}: {str(e)}")
    
    return mcp


def main():
    """Main function to start the MCP server."""
    
    logger.info(f"Using API backend: {API_BASE_URL}")
    
    # Create the MCP server
    server = create_server()
    
    # Configure and start the server
    logger.info("Starting MCP server on 0.0.0.0:5555")
    logger.info("Server will be accessible via SSE transport")
    logger.info("MCP endpoint: https://sa3mcp.b3lo.de/sse")
    
    try:
        # Use FastMCP's built-in run method with SSE transport
        server.run(transport="sse", host="0.0.0.0", port=5555)
    except KeyboardInterrupt:
        logger.info("Server stopped by user")
    except Exception as e:
        logger.error(f"Server error: {e}")
        raise


if __name__ == "__main__":
    main()
