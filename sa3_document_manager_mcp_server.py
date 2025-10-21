#!/usr/bin/env python3
"""
3GPP SA3 Document Manager - MCP Server (SSE Transport)

MCP server using Server-Sent Events (SSE) for ChatGPT Desktop integration.
Can be exposed over HTTPS via reverse proxy.

Author: SA3 Delegate Helper
Version: 2.0 - SSE Transport for ChatGPT Desktop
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
CORS(app)  # Enable CORS for ChatGPT Desktop

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def construct_filter_from_description(description: dict) -> str:
    """Construct filter string from structured description"""
    filter_parts = []
    
    if description.get("title"):
        values = description["title"]
        quoted_values = [f'"{v}"' if ' ' in v else v for v in values]
        filter_parts.append(f"title={','.join(quoted_values)}")
    
    if description.get("source"):
        filter_parts.append(f"source={','.join(description['source'])}")
    
    if description.get("agenda"):
        filter_parts.append(f"agenda={','.join(description['agenda'])}")
    
    if description.get("agenda_desc"):
        values = description["agenda_desc"]
        quoted_values = [f'"{v}"' if ' ' in v else v for v in values]
        filter_parts.append(f"agenda_desc={','.join(quoted_values)}")
    
    if description.get("spec"):
        filter_parts.append(f"spec={','.join(description['spec'])}")
    
    if description.get("type"):
        filter_parts.append(f"type={','.join(description['type'])}")
    
    if description.get("release"):
        filter_parts.append(f"release={','.join(description['release'])}")
    
    if description.get("wi"):
        filter_parts.append(f"wi={','.join(description['wi'])}")
    
    logic = description.get("logic", "AND").upper()
    if logic == "AND":
        return " & ".join(filter_parts)
    elif logic == "OR":
        return " | ".join(filter_parts)
    else:
        return " & ".join(filter_parts)


@app.route('/sse', methods=['GET'])
def sse_endpoint():
    """SSE endpoint for MCP connection"""
    def generate():
        # Send initial connection message
        yield f"data: {json.dumps({'type': 'connection', 'status': 'connected'})}\n\n"
    
    return Response(generate(), mimetype='text/event-stream')


@app.route('/mcp/tools', methods=['GET'])
def list_tools():
    """List available MCP tools"""
    tools = [
        {
            "name": "list_meetings",
            "description": "Get a list of available 3GPP SA3 meetings from the FTP server",
            "inputSchema": {
                "type": "object",
                "properties": {
                    "limit": {
                        "type": "number",
                        "description": "Maximum number of meetings to return (default: 20)",
                        "default": 20
                    }
                }
            }
        },
        {
            "name": "get_filter_options",
            "description": "Get available filter options for a specific meeting",
            "inputSchema": {
                "type": "object",
                "properties": {
                    "meeting_number": {
                        "type": "number",
                        "description": "Meeting number (e.g., 124 for TSGS3_124)"
                    }
                },
                "required": ["meeting_number"]
            }
        },
        {
            "name": "generate_table",
            "description": "Generate a markdown table of filtered 3GPP SA3 documents",
            "inputSchema": {
                "type": "object",
                "properties": {
                    "meeting_number": {
                        "type": "number",
                        "description": "Meeting number (e.g., 124)"
                    },
                    "filter": {
                        "type": "string",
                        "description": "Filter expression (e.g., 'title=SCAS & source=Nokia')"
                    }
                },
                "required": ["meeting_number"]
            }
        },
        {
            "name": "construct_filter_from_natural_language",
            "description": "Helper to construct filter string from natural language",
            "inputSchema": {
                "type": "object",
                "properties": {
                    "title": {"type": "array", "items": {"type": "string"}},
                    "source": {"type": "array", "items": {"type": "string"}},
                    "agenda": {"type": "array", "items": {"type": "string"}},
                    "agenda_desc": {"type": "array", "items": {"type": "string"}},
                    "spec": {"type": "array", "items": {"type": "string"}},
                    "type": {"type": "array", "items": {"type": "string"}},
                    "release": {"type": "array", "items": {"type": "string"}},
                    "wi": {"type": "array", "items": {"type": "string"}},
                    "logic": {"type": "string", "enum": ["AND", "OR"], "default": "AND"}
                }
            }
        }
    ]
    
    return jsonify({"tools": tools})


@app.route('/mcp/call', methods=['POST'])
def call_tool():
    """Execute MCP tool call"""
    data = request.json
    tool_name = data.get("name")
    arguments = data.get("arguments", {})
    
    try:
        if tool_name == "list_meetings":
            limit = arguments.get("limit", 20)
            response = requests.get(f"{API_BASE_URL}/meetings", params={"limit": limit}, timeout=30)
            
            if response.ok:
                meetings_data = response.json()
                meetings = meetings_data.get("meetings", [])
                result = f"Found {len(meetings)} meetings:\n\n"
                for i, meeting in enumerate(meetings, 1):
                    result += f"{i}. {meeting}\n"
                
                return jsonify({"content": [{"type": "text", "text": result}]})
            else:
                error = response.json().get("error", "Unknown error")
                return jsonify({"content": [{"type": "text", "text": f"Error: {error}"}]})
        
        elif tool_name == "get_filter_options":
            meeting_number = arguments.get("meeting_number")
            response = requests.get(
                f"{API_BASE_URL}/filter_options",
                params={"meeting_number": meeting_number},
                timeout=30
            )
            
            if response.ok:
                data = response.json()
                options = data.get("filter_options", {})
                
                result = f"Filter options for meeting {data.get('meeting')}:\n\n"
                for key, values in options.items():
                    result += f"**{key.replace('_', ' ').title()}**:\n"
                    if isinstance(values, list) and values:
                        if key in ['title', 'agenda_desc']:
                            result += f"  Use: {key}=keyword1,keyword2\n"
                        else:
                            sample = values[:10]
                            result += f"  {', '.join(str(v) for v in sample)}"
                            if len(values) > 10:
                                result += f" ... ({len(values)} total)"
                            result += "\n"
                    result += "\n"
                
                return jsonify({"content": [{"type": "text", "text": result}]})
            else:
                error = response.json().get("error", "Unknown error")
                return jsonify({"content": [{"type": "text", "text": f"Error: {error}"}]})
        
        elif tool_name == "construct_filter_from_natural_language":
            filter_str = construct_filter_from_description(arguments)
            result = f"Constructed filter:\n\n``````\n\n"
            result += "Use this filter with the generate_table tool."
            return jsonify({"content": [{"type": "text", "text": result}]})
        
        elif tool_name == "generate_table":
            meeting_number = arguments.get("meeting_number")
            filter_str = arguments.get("filter", "")
            
            payload = {
                "meeting_number": meeting_number,
                "filter": filter_str
            }
            
            response = requests.post(
                f"{API_BASE_URL}/table",
                json=payload,
                headers={"Content-Type": "application/json"},
                timeout=120
            )
            
            if response.ok:
                markdown_table = response.text
                return jsonify({"content": [{"type": "text", "text": markdown_table}]})
            else:
                try:
                    error_data = response.json()
                    error = error_data.get("error", "Unknown error")
                except:
                    error = response.text
                return jsonify({"content": [{"type": "text", "text": f"Error: {error}"}]})
        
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
        "service": "SA3 MCP Server (SSE)",
        "api_url": API_BASE_URL
    })


if __name__ == '__main__':
    print("\n" + "="*70)
    print("   3GPP SA3 Document Manager - MCP Server (SSE)")
    print("   Version 2.0")
    print("="*70)
    print(f"\nAPI Backend: {API_BASE_URL}")
    print("Starting SSE server on http://127.0.0.1:5555")
    print("\nMCP Endpoint: http://localhost:5555/sse")
    print("\n" + "="*70 + "\n")
    
    app.run(host='127.0.0.1', port=5555, debug=False)
