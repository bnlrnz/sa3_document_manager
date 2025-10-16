#!/usr/bin/env python3
"""
3GPP SA3 Document Manager - MCP Server

Model Context Protocol server that allows AI agents to interact with the SA3 Document Manager API.
Converts natural language queries into structured filter syntax.

Author: SA3 Delegate Helper
Version: 1.0 - MCP Integration

Add the MCP configuration to your Claude Desktop config file:
    macOS: ~/Library/Application Support/Claude/claude_desktop_config.json
    Windows: %APPDATA%\Claude\claude_desktop_config.json
{
  "mcpServers": {
    "sa3-documents": {
      "command": "python",
      "args": ["/full/path/to/sa3_document_manager_mcp_server.py"],
      "env": {}
    }
  }
}
"""

import json
import asyncio
import requests
from typing import Any, Sequence
from mcp.server import Server
from mcp.types import (
    Resource,
    Tool,
    TextContent,
    ImageContent,
    EmbeddedResource,
    LoggingLevel
)
import mcp.server.stdio

# Configuration
API_BASE_URL = "http://127.0.0.1:5000"

# Initialize MCP server
app = Server("sa3-document-manager")


def construct_filter_from_description(description: dict) -> str:
    """
    Construct filter string from structured description
    
    Args:
        description: Dict with filter criteria like:
            {
                "title": ["SCAS", "Security Assurance"],
                "source": ["Nokia", "Huawei"],
                "agenda": ["6.1", "6.2"],
                "agenda_desc": ["Network Slicing"],
                "spec": ["33.501"],
                "type": ["CR", "discussion"],
                "release": ["Rel-18"],
                "wi": ["PQC_5G"],
                "logic": "AND"  # or "OR", default AND
            }
    
    Returns:
        Filter string like: "title=SCAS,\"Security Assurance\" & source=Nokia,Huawei"
    """
    filter_parts = []
    
    # Process each filter criterion
    if description.get("title"):
        values = description["title"]
        # Quote multi-word values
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
    
    # Join with appropriate logic operator
    logic = description.get("logic", "AND").upper()
    if logic == "AND":
        return " & ".join(filter_parts)
    elif logic == "OR":
        return " | ".join(filter_parts)
    else:
        return " & ".join(filter_parts)


@app.list_tools()
async def list_tools() -> list[Tool]:
    """List available tools for the MCP client"""
    return [
        Tool(
            name="list_meetings",
            description="Get a list of available 3GPP SA3 meetings from the FTP server",
            inputSchema={
                "type": "object",
                "properties": {
                    "limit": {
                        "type": "number",
                        "description": "Maximum number of meetings to return (default: 20)",
                        "default": 20
                    }
                }
            }
        ),
        Tool(
            name="get_filter_options",
            description="Get available filter options for a specific meeting, including agenda items, sources, types, etc.",
            inputSchema={
                "type": "object",
                "properties": {
                    "meeting_number": {
                        "type": "number",
                        "description": "Meeting number (e.g., 124 for TSGS3_124)"
                    }
                },
                "required": ["meeting_number"]
            }
        ),
        Tool(
            name="generate_table",
            description="""Generate a markdown table of filtered 3GPP SA3 documents. 
            
            Filter syntax supports:
            - Boolean operators: & (AND), | (OR), ~ (NOT)
            - Multiple values per field (comma-separated, acts as OR)
            - Quoted strings for multi-word terms
            
            Available filter fields:
            - title: Keywords in document title
            - agenda: Agenda item numbers (e.g., "6.1", "6.2")
            - agenda_desc: Keywords in agenda item description
            - source: Company sources (e.g., "Nokia", "Huawei", "BSI")
            - spec: Specification numbers (e.g., "33.501", "24.501")
            - type: Document type (e.g., "CR", "discussion", "LS")
            - release: 3GPP release (e.g., "Rel-18", "Rel-19")
            - wi: Work items (e.g., "PQC_5G")
            
            Examples:
            - Simple: title=SCAS source=Nokia
            - Boolean AND: title=security & source=Nokia
            - Boolean OR: title=SCAS | agenda_desc="Security Assurance"
            - Negation: source=~Femto
            - Complex: title="Machine Learning" | agenda_desc="Network Slicing" & source=Nokia,Huawei
            - Multi-word: title="post quantum cryptography",security
            """,
            inputSchema={
                "type": "object",
                "properties": {
                    "meeting_number": {
                        "type": "number",
                        "description": "Meeting number (e.g., 124 for TSGS3_124)"
                    },
                    "filter": {
                        "type": "string",
                        "description": "Filter expression using the syntax described above. Leave empty for all documents."
                    }
                },
                "required": ["meeting_number"]
            }
        ),
        Tool(
            name="construct_filter_from_natural_language",
            description="""Helper tool to construct a filter string from natural language description.
            
            This tool helps convert user intent into proper filter syntax. Use this when the user
            describes what they want in natural language rather than providing a structured filter.
            
            The tool takes structured criteria and generates the proper filter syntax with:
            - Proper quoting for multi-word terms
            - Boolean operators (AND/OR)
            - Comma-separated values for OR within same field
            
            After getting the filter string from this tool, use it with generate_table.
            """,
            inputSchema={
                "type": "object",
                "properties": {
                    "title": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "Keywords to search in document title"
                    },
                    "source": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "Company sources (e.g., Nokia, Huawei, BSI)"
                    },
                    "agenda": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "Agenda item numbers (e.g., 6.1, 6.2)"
                    },
                    "agenda_desc": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "Keywords in agenda item description"
                    },
                    "spec": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "Specification numbers"
                    },
                    "type": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "Document types (CR, discussion, LS, etc.)"
                    },
                    "release": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "3GPP releases (Rel-18, Rel-19, etc.)"
                    },
                    "wi": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "Work items"
                    },
                    "logic": {
                        "type": "string",
                        "enum": ["AND", "OR"],
                        "description": "Logic to combine different filter criteria (default: AND)",
                        "default": "AND"
                    }
                }
            }
        )
    ]


@app.call_tool()
async def call_tool(name: str, arguments: Any) -> Sequence[TextContent]:
    """Handle tool calls from the MCP client"""
    
    try:
        if name == "list_meetings":
            limit = arguments.get("limit", 20)
            response = requests.get(f"{API_BASE_URL}/meetings", params={"limit": limit})
            
            if response.ok:
                data = response.json()
                meetings = data.get("meetings", [])
                result = f"Found {len(meetings)} meetings:\n\n"
                for i, meeting in enumerate(meetings, 1):
                    result += f"{i}. {meeting}\n"
                
                return [TextContent(type="text", text=result)]
            else:
                error = response.json().get("error", "Unknown error")
                return [TextContent(type="text", text=f"Error: {error}")]
        
        elif name == "get_filter_options":
            meeting_number = arguments.get("meeting_number")
            response = requests.get(
                f"{API_BASE_URL}/filter_options",
                params={"meeting_number": meeting_number}
            )
            
            if response.ok:
                data = response.json()
                options = data.get("filter_options", {})
                
                result = f"Filter options for meeting {data.get('meeting')}:\n\n"
                
                for key, values in options.items():
                    result += f"**{key.replace('_', ' ').title()}**:\n"
                    if isinstance(values, list) and values:
                        if key in ['title', 'agenda_desc']:
                            result += f"  Use: {key}=keyword1,keyword2 or {key}=\"multi word\"\n"
                        else:
                            sample = values[:10]
                            result += f"  {', '.join(str(v) for v in sample)}"
                            if len(values) > 10:
                                result += f" ... ({len(values)} total)"
                            result += "\n"
                    result += "\n"
                
                return [TextContent(type="text", text=result)]
            else:
                error = response.json().get("error", "Unknown error")
                return [TextContent(type="text", text=f"Error: {error}")]
        
        elif name == "construct_filter_from_natural_language":
            filter_str = construct_filter_from_description(arguments)
            result = f"Constructed filter:\n\n``````\n\n"
            result += "You can now use this filter with the generate_table tool."
            return [TextContent(type="text", text=result)]
        
        elif name == "generate_table":
            meeting_number = arguments.get("meeting_number")
            filter_str = arguments.get("filter", "")
            
            payload = {
                "meeting_number": meeting_number,
                "filter": filter_str
            }
            
            response = requests.post(
                f"{API_BASE_URL}/table",
                json=payload,
                headers={"Content-Type": "application/json"}
            )
            
            if response.ok:
                markdown_table = response.text
                return [TextContent(type="text", text=markdown_table)]
            else:
                try:
                    error_data = response.json()
                    error = error_data.get("error", "Unknown error")
                except:
                    error = response.text
                return [TextContent(type="text", text=f"Error generating table: {error}")]
        
        else:
            return [TextContent(type="text", text=f"Unknown tool: {name}")]
    
    except Exception as e:
        return [TextContent(type="text", text=f"Error: {str(e)}")]


async def main():
    """Main entry point for the MCP server"""
    async with mcp.server.stdio.stdio_server() as (read_stream, write_stream):
        await app.run(
            read_stream,
            write_stream,
            app.create_initialization_options()
        )


if __name__ == "__main__":
    print("Starting SA3 Document Manager MCP Server...")
    asyncio.run(main())
