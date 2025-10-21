#!/usr/bin/env python3
"""
3GPP SA3 Document Manager - ChatGPT-Compatible MCP Server

MCP server implementing required 'search' and 'fetch' tools for ChatGPT integration.
Compliant with OpenAI MCP specification.

Author: SA3 Delegate Helper
Version: 3.0 - ChatGPT-Compatible with search/fetch tools
"""

from flask import Flask, request, jsonify, Response
from flask_cors import CORS
import json
import requests
import logging
from typing import Any, Dict, List
import os

# Configuration
API_BASE_URL = os.getenv("API_BASE_URL", "http://sa3.b3lo.de")

# Initialize Flask app
app = Flask(__name__)
CORS(app)

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


@app.route('/sse', methods=['GET'])
def sse_endpoint():
    """SSE endpoint for MCP connection"""
    def generate():
        # Send initial connection message
        yield f"data: {json.dumps({'type': 'connection', 'status': 'connected'})}\n\n"
    
    return Response(generate(), mimetype='text/event-stream')


@app.route('/mcp/tools', methods=['GET'])
def list_tools():
    """
    List available MCP tools.
    ChatGPT requires exactly 'search' and 'fetch' tools.
    """
    tools = [
        {
            "name": "search",
            "description": """Search for 3GPP SA3 documents by query. Returns a list of relevant documents 
            with their IDs, titles, and URLs. Use this to find documents matching specific criteria like 
            keywords, companies, agenda items, or specifications.""",
            "inputSchema": {
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": """Search query for 3GPP documents. Can include:
                        - Keywords (e.g., "SCAS", "security", "authentication")
                        - Company names (e.g., "Nokia", "Huawei", "BSI")
                        - Agenda items (e.g., "6.1", "6.2")
                        - Specifications (e.g., "33.501")
                        - Meeting number (e.g., "meeting:124")
                        
                        Examples:
                        - "SCAS documents from Nokia"
                        - "security authentication from meeting 124"
                        - "agenda 6.1 specifications"
                        """
                    }
                },
                "required": ["query"]
            }
        },
        {
            "name": "fetch",
            "description": """Retrieve the full content of a specific 3GPP document by its ID. 
            Use this after finding documents with the search tool to get complete document details, 
            full text content, and proper citations.""",
            "inputSchema": {
                "type": "object",
                "properties": {
                    "id": {
                        "type": "string",
                        "description": "Document ID (TDoc number) returned from search results, e.g., 'S3-253111'"
                    }
                },
                "required": ["id"]
            }
        }
    ]
    
    return jsonify({"tools": tools})


def parse_search_query(query: str) -> dict:
    """
    Parse natural language search query into filter parameters.
    
    Extracts:
    - Meeting number (meeting:124)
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
    import re
    meeting_match = re.search(r'meeting:?\s*(\d+)', query, re.IGNORECASE)
    if meeting_match:
        filters["meeting"] = int(meeting_match.group(1))
        query = re.sub(r'meeting:?\s*\d+', '', query, flags=re.IGNORECASE)
    
    # Known companies
    companies = ['Nokia', 'Huawei', 'Ericsson', 'BSI', 'Qualcomm', 'Samsung', 'Apple', 'ZTE', 'Intel']
    for company in companies:
        if company.lower() in query.lower():
            filters["companies"].append(company)
            query = query.replace(company, '').replace(company.lower(), '')
    
    # Extract agenda items (format: X.Y or just X)
    agenda_matches = re.findall(r'\b\d+\.\d+\b|\bagenda\s+(\d+)\b', query, re.IGNORECASE)
    filters["agenda"] = [match if match else match for match in agenda_matches if match]
    
    # Remaining words as keywords
    keywords = [word.strip() for word in query.split() if len(word.strip()) > 2]
    filters["keywords"] = [kw for kw in keywords if kw.lower() not in ['from', 'the', 'and', 'for', 'with']]
    
    return filters


@app.route('/mcp/call', methods=['POST'])
def call_tool():
    """
    Execute MCP tool call.
    Must return response in exact format required by ChatGPT.
    """
    data = request.json
    tool_name = data.get("name")
    arguments = data.get("arguments", {})
    
    try:
        if tool_name == "search":
            query = arguments.get("query", "")
            
            if not query:
                return jsonify({
                    "content": [{
                        "type": "text",
                        "text": json.dumps({"results": []})
                    }]
                })
            
            logger.info(f"Search query: {query}")
            
            # Parse the query
            parsed = parse_search_query(query)
            logger.info(f"Parsed query: {parsed}")
            
            # Get meeting number (default to latest if not specified)
            meeting_number = parsed["meeting"]
            if not meeting_number:
                # Get latest meeting
                try:
                    meetings_resp = requests.get(f"{API_BASE_URL}/meetings", params={"limit": 1}, timeout=10)
                    if meetings_resp.ok:
                        meetings = meetings_resp.json().get("meetings", [])
                        if meetings:
                            # Extract number from meeting name (e.g., TSGS3_124_Wuhan -> 124)
                            import re
                            match = re.search(r'TSGS3_(\d+)', meetings[0])
                            if match:
                                meeting_number = int(match.group(1))
                except Exception as e:
                    logger.error(f"Error getting latest meeting: {e}")
                    meeting_number = 124  # Fallback
            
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
            
            logger.info(f"Filter expression: {filter_expr}")
            logger.info(f"Meeting: {meeting_number}")
            
            # Call backend API to get filtered documents
            try:
                api_response = requests.post(
                    f"{API_BASE_URL}/filter_preview",
                    json={"meeting_number": meeting_number, "filter": filter_expr},
                    timeout=30
                )
                
                if api_response.ok:
                    docs = api_response.json().get("documents", [])
                    
                    # Format results according to ChatGPT requirements
                    results = []
                    for doc in docs[:20]:  # Limit to 20 results
                        tdoc = doc.get("TDoc", "")
                        results.append({
                            "id": tdoc,
                            "title": f"{tdoc}: {doc.get('Title', 'Untitled')}",
                            "url": f"https://sa3.b3lo.de/document/{tdoc}"
                        })
                    
                    # Return in required format
                    response_text = json.dumps({"results": results})
                    return jsonify({
                        "content": [{
                            "type": "text",
                            "text": response_text
                        }]
                    })
                else:
                    logger.error(f"API error: {api_response.status_code}")
                    return jsonify({
                        "content": [{
                            "type": "text",
                            "text": json.dumps({"results": []})
                        }]
                    })
            
            except Exception as e:
                logger.error(f"Error calling API: {e}")
                return jsonify({
                    "content": [{
                        "type": "text",
                        "text": json.dumps({"results": []})
                    }]
                })
        
        elif tool_name == "fetch":
            doc_id = arguments.get("id", "")
            
            if not doc_id:
                return jsonify({"error": "Document ID is required"}), 400
            
            logger.info(f"Fetching document: {doc_id}")
            
            # Call backend API to get full document details
            try:
                api_response = requests.get(
                    f"{API_BASE_URL}/document/{doc_id}",
                    timeout=30
                )
                
                if api_response.ok:
                    doc = api_response.json()
                    
                    # Format according to ChatGPT requirements
                    result = {
                        "id": doc_id,
                        "title": f"{doc_id}: {doc.get('Title', 'Untitled')}",
                        "text": f"""TDoc: {doc_id}
Title: {doc.get('Title', 'N/A')}
Source: {doc.get('Source', 'N/A')}
Agenda Item: {doc.get('Agenda item', 'N/A')}
Type: {doc.get('Type', 'N/A')}
Specification: {doc.get('Spec', 'N/A')}
Release: {doc.get('Release', 'N/A')}

Full document details available at: https://sa3.b3lo.de/document/{doc_id}
""",
                        "url": f"https://sa3.b3lo.de/document/{doc_id}",
                        "metadata": {
                            "source": doc.get("Source"),
                            "type": doc.get("Type"),
                            "agenda": doc.get("Agenda item"),
                            "spec": doc.get("Spec")
                        }
                    }
                    
                    # Return in required format
                    response_text = json.dumps(result)
                    return jsonify({
                        "content": [{
                            "type": "text",
                            "text": response_text
                        }]
                    })
                else:
                    return jsonify({
                        "error": f"Document {doc_id} not found"
                    }), 404
            
            except Exception as e:
                logger.error(f"Error fetching document: {e}")
                return jsonify({"error": str(e)}), 500
        
        else:
            return jsonify({"error": f"Unknown tool: {tool_name}"}), 400
    
    except Exception as e:
        logger.error(f"Error in tool call: {str(e)}")
        return jsonify({"error": str(e)}), 500


@app.route('/health', methods=['GET'])
def health():
    """Health check endpoint"""
    return jsonify({
        "status": "healthy",
        "service": "SA3 MCP Server (ChatGPT-Compatible)",
        "api_url": API_BASE_URL,
        "tools": ["search", "fetch"]
    })


if __name__ == '__main__':
    print("\n" + "="*70)
    print("   3GPP SA3 Document Manager - ChatGPT-Compatible MCP Server")
    print("   Version 3.0")
    print("="*70)
    print(f"\nAPI Backend: {API_BASE_URL}")
    print("Starting SSE server on http://127.0.0.1:5555")
    print("\nMCP Endpoint: https://sa3mcp.b3lo.de/sse")
    print("Required tools: search, fetch")
    print("\n" + "="*70 + "\n")
    
    app.run(host='127.0.0.1', port=5555, debug=False)
