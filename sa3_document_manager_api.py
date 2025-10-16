#!/usr/bin/env python3
"""
3GPP SA3 Document Manager - REST API Server

A Flask-based REST API that provides batch operations for SA3 document management.
Wraps the SA3DocumentManager class for remote/programmatic access.

Author: SA3 Delegate Helper
Version: 1.0 - REST API for Batch Operations
"""

from flask import Flask, request, jsonify, Response
from flask_cors import CORS
import logging
from typing import Dict, Any
import traceback

# Import your existing manager
from sa3_document_manager import SA3DocumentManager

# Initialize Flask app
app = Flask(__name__)
CORS(app)  # Enable CORS for cross-origin requests

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Global manager instance (you could also create per-request)
manager = SA3DocumentManager()


@app.route('/health', methods=['GET'])
def health_check():
    """Health check endpoint"""
    return jsonify({
        "status": "healthy",
        "service": "SA3 Document Manager API",
        "version": "1.0"
    })


@app.route('/meetings', methods=['GET'])
def get_meetings():
    """
    Get list of available meetings
    
    Query params:
        limit (int): Maximum number of meetings to return (default: 20)
    
    Returns:
        JSON with list of meeting names
    """
    try:
        limit = request.args.get('limit', default=20, type=int)
        meetings = manager.get_available_meetings(limit=limit)
        
        return jsonify({
            "success": True,
            "meetings": meetings,
            "count": len(meetings)
        })
    except Exception as e:
        logger.error(f"Error getting meetings: {str(e)}")
        return jsonify({
            "success": False,
            "error": str(e)
        }), 500


@app.route('/table', methods=['POST'])
def get_table():
    """
    Generate markdown table from filtered documents
    
    Request body (JSON):
        {
            "meeting_number": 124,  # or "TSGS3_124_Wuhan"
            "filter": "title=SCAS & source=Nokia",  # optional
            "company": "BSI",  # optional, defaults to BSI
            "exclude_own": false  # optional, defaults to false
        }
    
    Returns:
        Plain text markdown table
    """
    try:
        data = request.get_json()
        
        if not data:
            return jsonify({
                "success": False,
                "error": "No JSON body provided"
            }), 400
        
        meeting_number = data.get('meeting_number')
        filter_str = data.get('filter', '')
        company = data.get('company', manager.my_company)
        exclude_own = data.get('exclude_own', False)
        
        if not meeting_number:
            return jsonify({
                "success": False,
                "error": "meeting_number is required"
            }), 400
        
        # Select meeting and auto-download index
        logger.info(f"Selecting meeting: {meeting_number}")
        manager.select_meeting(str(meeting_number))
        
        # Apply filter if provided
        if filter_str:
            logger.info(f"Applying filter: {filter_str}")
            if any(op in filter_str for op in ['&', '|', '~']):
                filtered_docs = manager.apply_boolean_filters(filter_str)
            else:
                filtered_docs = manager.apply_filters_simple_fallback(filter_str)
        else:
            filtered_docs = manager.documents_df
        
        if filtered_docs is None or filtered_docs.empty:
            return jsonify({
                "success": False,
                "error": "No documents found matching criteria"
            }), 404
        
        # Generate table
        logger.info(f"Generating table for {len(filtered_docs)} documents")
        
        if exclude_own:
            table_title = f"Other Companies' Contributions (excluding {manager.my_company})"
            markdown_table = manager.create_contribution_table(
                filtered_docs,
                exclude_own=True,
                table_title=table_title
            )
        elif company:
            table_title = f"{company} Contributions"
            markdown_table = manager.create_contribution_table(
                filtered_docs,
                company_name=company,
                table_title=table_title
            )
        else:
            markdown_table = manager.create_contribution_table(
                filtered_docs,
                table_title="Filtered Contributions"
            )
        
        # Return as plain text
        return Response(markdown_table, mimetype='text/plain')
        
    except Exception as e:
        logger.error(f"Error generating table: {str(e)}")
        logger.error(traceback.format_exc())
        return jsonify({
            "success": False,
            "error": str(e),
            "traceback": traceback.format_exc()
        }), 500


@app.route('/filter_options', methods=['GET'])
def get_filter_options():
    """
    Get available filter options for current meeting
    
    Query params:
        meeting_number (int): Meeting to get options for (optional if already selected)
    
    Returns:
        JSON with filter options
    """
    try:
        meeting_number = request.args.get('meeting_number')
        
        if meeting_number:
            manager.select_meeting(str(meeting_number))
        
        if manager.documents_df is None:
            return jsonify({
                "success": False,
                "error": "No meeting selected. Provide meeting_number parameter."
            }), 400
        
        options = manager.get_filter_options()
        
        return jsonify({
            "success": True,
            "meeting": manager.current_meeting,
            "filter_options": options
        })
        
    except Exception as e:
        logger.error(f"Error getting filter options: {str(e)}")
        return jsonify({
            "success": False,
            "error": str(e)
        }), 500


if __name__ == '__main__':
    print("\n" + "="*70)
    print("   3GPP SA3 Document Manager - REST API Server")
    print("   Version 1.0")
    print("="*70)
    print("\nStarting server on http://localhost:5000")
    print("\nAvailable endpoints:")
    print("  GET  /health              - Health check")
    print("  GET  /meetings            - List available meetings")
    print("  POST /table               - Generate markdown table")
    print("  GET  /filter_options      - Get filter options")
    print("\n" + "="*70 + "\n")
    
    app.run(host='0.0.0.0', port=5000, debug=True)
