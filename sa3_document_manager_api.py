#!/usr/bin/env python3

"""
3GPP SA3 Document Manager - REST API Server with Web UI

A Flask-based REST API that provides batch operations for SA3 document management.
Wraps the SA3DocumentManager class for remote/programmatic access.
Includes a minimal web UI for browser-based interaction (CSP-safe, no inline JavaScript).

Author: SA3 Delegate Helper
Version: 1.2 - REST API with Web UI (CSP-compliant)
"""

from flask import Flask, request, jsonify, Response, render_template_string
from flask_cors import CORS
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, Any
import tomllib
import traceback

# Import your existing manager
from sa3_document_manager import SA3DocumentManager, get_sorted_df

# Initialize Flask app
app = Flask(__name__)
CORS(app)  # Enable CORS for cross-origin requests

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Global manager instance
manager = SA3DocumentManager()

APP_NAME = "SA3 Document Manager"
STATIC_VERSION = "1.2"
INDEX_GLOB = "meeting_index_*.xlsx"


def _read_version() -> str:
    """Read the project version from pyproject.toml, falling back to a static value."""
    pyproject = Path(__file__).resolve().parent / "pyproject.toml"
    try:
        with pyproject.open("rb") as fh:
            data = tomllib.load(fh)
    except (OSError, tomllib.TOMLDecodeError):
        return STATIC_VERSION

    project = data.get("project")
    if isinstance(project, dict):
        version = project.get("version")
        if isinstance(version, str) and version.strip():
            return version.strip()
    return STATIC_VERSION


APP_VERSION = _read_version()


def _cached_index_manifest(directory: Path | None = None) -> Dict[str, Any]:
    """Describe cached meeting indexes in a directory without any network access."""
    directory = directory or Path.cwd()
    indexes = []
    for path in directory.glob(INDEX_GLOB):
        try:
            indexes.append((path, path.stat().st_mtime))
        except OSError:
            # A file can disappear between the glob and the stat; ignore it.
            continue

    if not indexes:
        return {"updated_at": None, "count": 0}

    newest_mtime = max(mtime for _, mtime in indexes)
    return {
        "updated_at": datetime.fromtimestamp(newest_mtime, tz=timezone.utc).isoformat(),
        "count": len(indexes),
    }


# HTML Template for Web UI (CSP-safe - no inline JavaScript)
HTML_TEMPLATE = """
<!DOCTYPE html>
<html>
<head>
    <title>3GPP SA3 Document Manager - Web UI</title>
    <link rel="icon" type="image/svg+xml" href="{{ url_for('static', filename='favicon.svg') }}">
    <link rel="alternate icon" type="image/x-icon" href="{{ url_for('static', filename='favicon.ico') }}">
    <style>
        :root {
            color-scheme: dark;
            --bg: #121517; --panel: #1b1f22; --text: #e8ecef; --line: #2c3338;
            --muted: #9ba3aa; --accent: #79c79b; --accent-soft: #193326;
            --warn: #f0b36a; --warn-soft: #33240f;
            --bad: #f07a72;
        }
        * { box-sizing: border-box; }
        body {
            margin: 0;
            font: 15px/1.5 system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
            background: var(--bg);
            color: var(--text);
        }
        main {
            max-width: 1040px;
            margin: 0 auto;
            padding: 2rem 1rem 4rem;
        }
        h1 {
            margin: 0 0 .25rem;
            font-size: 1.6rem;
            letter-spacing: -.02em;
        }
        .sub {
            color: var(--muted);
            margin: 0 0 1.5rem;
        }
        h2 {
            font-size: 1.1rem;
            margin: 0 0 .9rem;
        }
        .section {
            background: var(--panel);
            border: 1px solid var(--line);
            border-radius: 8px;
            padding: 1.1rem 1.15rem;
            margin: 1rem 0;
        }
        label {
            display: block;
            margin-top: .75rem;
            color: var(--muted);
            font-size: .85rem;
            font-weight: 600;
            letter-spacing: .02em;
        }
        select, textarea, input[type="text"], input[type="search"] {
            width: 100%;
            padding: .5rem .65rem;
            margin-top: .3rem;
            border: 1px solid var(--line);
            border-radius: 6px;
            background: var(--bg);
            color: var(--text);
            font: inherit;
        }
        textarea {
            font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
            font-size: .9rem;
            min-height: 80px;
            resize: vertical;
        }
        select:focus, textarea:focus, input:focus {
            outline: 2px solid var(--accent);
            outline-offset: 2px;
            border-color: var(--accent);
        }
        select:disabled, textarea:disabled, input:disabled {
            color: var(--muted);
            cursor: not-allowed;
            opacity: .7;
        }
        button {
            font: inherit;
            padding: .45rem .9rem;
            margin-top: .75rem;
            margin-right: .35rem;
            border: 1px solid var(--line);
            border-radius: 6px;
            background: var(--panel);
            color: var(--text);
            cursor: pointer;
        }
        button:hover:not(:disabled) {
            border-color: var(--accent);
            color: var(--accent);
        }
        button:focus-visible {
            outline: 2px solid var(--accent);
            outline-offset: 2px;
        }
        button:disabled {
            color: var(--muted);
            cursor: not-allowed;
            opacity: .6;
        }
        .form-row {
            display: flex;
            gap: .75rem;
            align-items: flex-end;
            flex-wrap: wrap;
        }
        .form-row label {
            flex: 1 1 16rem;
            margin: 0;
        }
        .form-row select {
            margin: 0;
            flex: 1 1 18rem;
        }
        .form-row button {
            margin: 0;
            white-space: nowrap;
        }
        .status {
            background: var(--bg);
            border: 1px solid var(--line);
            border-radius: 6px;
            padding: .65rem .8rem;
            margin: .9rem 0 0;
            color: var(--muted);
        }
        .status strong { color: var(--text); }
        .filter-info {
            background: var(--accent-soft);
            border-left: 3px solid var(--accent);
            border-radius: 6px;
            padding: .75rem .9rem;
            margin: .5rem 0 1rem;
            font-size: .86rem;
            color: var(--muted);
        }
        .filter-info strong { color: var(--text); }
        .filter-info code { color: var(--accent); background: transparent; padding: 0; }
        .filter-options {
            background: var(--bg);
            border: 1px solid var(--line);
            border-radius: 6px;
            padding: .65rem .8rem;
            margin-top: .5rem;
            max-height: 300px;
            overflow-y: auto;
            font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
            font-size: .8rem;
            color: var(--muted);
            white-space: pre-wrap;
        }
        .error, .success {
            border: 1px solid var(--line);
            border-left: 3px solid var(--bad);
            border-radius: 6px;
            padding: .65rem .8rem;
            margin: 1rem 0;
            background: var(--panel);
        }
        .error { border-left-color: var(--bad); color: var(--bad); }
        .error strong { color: var(--text); }
        .success { border-left-color: var(--accent); color: var(--accent); }
        .success strong { color: var(--text); }
        pre {
            background: var(--bg);
            border: 1px solid var(--line);
            border-radius: 6px;
            padding: .8rem;
            margin: 0;
            color: var(--text);
            overflow-x: auto;
            font-size: .8rem;
            font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
        }
        details { margin: .6rem 0 0; }
        summary {
            cursor: pointer;
            color: var(--muted);
            font-size: .85rem;
        }
        summary:hover { color: var(--accent); }
        summary:focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; }
        code {
            background: var(--bg);
            border: 1px solid var(--line);
            border-radius: 4px;
            padding: .05rem .3rem;
            font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
            font-size: .85em;
        }
        .loading {
            display: none;
            color: var(--muted);
            font-style: italic;
        }
        .loading.show { display: inline; }
        @media (max-width: 600px) {
            .form-row { align-items: stretch; }
            .form-row label, .form-row select, .form-row button { flex: 1 1 100%; }
        }
        .title-icon {
            flex: none;
            width: 1em;
            height: 1em;
            border-radius: 6px;
            vertical-align: middle;
        }
    </style>
</head>
<body>
<main>
    <h1><img class="title-icon" src="{{ url_for('static', filename='favicon.svg') }}" alt="" aria-hidden="true"> SA3 Document Manager</h1>
    <p class="sub">Browse SA3 meetings, filter contributions, and generate markdown tables.</p>

    {% if error %}
    <div class="error">
        <strong>Error:</strong> {{ error }}
    </div>
    {% endif %}

    {% if success %}
    <div class="success">
        <strong>Success:</strong> {{ success }}
    </div>
    {% endif %}

    <div class="section">
        <h2>1. Select Meeting</h2>
        <form method="POST" action="/webui" id="meetingForm">
            <input type="hidden" name="action" value="select_meeting">
            <div class="form-row">
                <label for="meeting">Meeting:</label>
                <select name="meeting" id="meeting" required>
                    <option value="">-- Select a meeting --</option>
                    {% for meeting in meetings %}
                    <option value="{{ meeting }}" {% if selected_meeting == meeting %}selected{% endif %}>
                        {{ meeting }}
                    </option>
                    {% endfor %}
                </select>
                <button type="submit" id="meetingBtn">Load Meeting</button>
                <span class="loading" id="meetingLoading">Loading...</span>
            </div>
        </form>

        {% if selected_meeting %}
        <div class="status">
            <strong>Current Meeting:</strong> {{ selected_meeting }}<br>
            <strong>Total Documents:</strong> {{ total_docs }}
        </div>
        {% endif %}
    </div>

    {% if selected_meeting %}
    <div class="section">
        <h2>2. Filter Options</h2>
        <div class="filter-info">
            <strong>Filter Syntax:</strong><br>
            • Simple OR: <code>title=SCAS,Nokia</code><br>
            • Boolean AND: <code>title=SCAS & source=Nokia</code><br>
            • Boolean OR: <code>title=SCAS | agenda_desc=Security</code><br>
            • Negation: <code>source=~Femto</code><br>
            • Quotes for phrases: <code>title="post quantum"</code>
        </div>

        {% if filter_options %}
        <details>
            <summary><strong>Available Filter Values (click to expand)</strong></summary>
            <div class="filter-options">{{ filter_options_text }}</div>
        </details>
        {% endif %}

        <form method="POST" action="/webui" id="filterForm">
            <input type="hidden" name="action" value="apply_filter">
            <input type="hidden" name="meeting" value="{{ selected_meeting }}">
            
            <label for="filter">Filter Expression:</label>
            <textarea name="filter" id="filter" placeholder="e.g., title=SCAS & source=Nokia">{{ current_filter }}</textarea>
            <div style="margin-top: 10px;">
                <button type="submit" id="filterBtn">Apply Filter</button>
                <span class="loading" id="filterLoading">Applying filter...</span>
            </div>
        </form>

        {% if filtered_count is not none %}
        <div class="status">
            <strong>Filtered Documents:</strong> {{ filtered_count }}
        </div>
        {% endif %}
    </div>

    {% if result_table %}
    <div class="section">
        <h2>3. Results (Markdown Table)</h2>
        <pre>{{ result_table }}</pre>
    </div>
    {% endif %}
    {% endif %}
</main>
</body>
</html>
"""

@app.route('/health', methods=['GET'])
def health_check():
    """Health check endpoint"""
    return jsonify({
        "status": "healthy",
        "service": "SA3 Document Manager API",
        "version": "1.2"
    })


@app.route('/api/status', methods=['GET'])
def get_status():
    """Machine-readable manifest of the app, its cached data, and public links."""
    indexes = _cached_index_manifest()
    if indexes["count"]:
        noun = "index" if indexes["count"] == 1 else "indexes"
        detail = f"{indexes['count']} cached meeting {noun} available."
    else:
        detail = "No cached meeting index found; select a meeting to download one."

    return jsonify({
        "name": APP_NAME,
        "version": APP_VERSION,
        "health": {"ok": True, "detail": detail},
        "data": {
            "updated_at": indexes["updated_at"],
            "counts": {"indexes": indexes["count"]},
        },
        "capabilities": [],
        "links": {
            "home": "/",
            "meetings": "/meetings",
            "filter_options": "/filter_options",
        },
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
        "filter": "title=SCAS & source=Nokia"  # optional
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
            manager.filter_params = filter_str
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


def select_meeting(request, manager, context):
    meeting = request.form.get('meeting')
    if meeting:
        try:
            logger.info(f"User selected meeting: {meeting}")
            loaded = manager.select_meeting(meeting)
            context['selected_meeting'] = manager.current_meeting
            context['total_docs'] = len(manager.documents_df) if manager.documents_df is not None else 0
            if not loaded or manager.documents_df is None:
                detail = getattr(manager, 'last_error', None) or 'index could not be loaded'
                context['error'] = f'Failed to load index for meeting {meeting}: {detail}'
            else:
                context['success'] = f'Meeting {meeting} selected and index loaded'
        except Exception as e:
            logger.error(f"Error selecting meeting: {str(e)}")
            context['error'] = f'Failed to select meeting: {str(e)}'
    else:
        if not manager.current_meeting:
            context['error'] = 'Please select a meeting'



@app.route('/webui', methods=['GET', 'POST'])
@app.route('/', methods=['GET', 'POST'])
def webui():
    """
    Minimal web UI that mimics the GUI functionality
    Uses plain HTML forms without inline JavaScript (CSP-compliant)
    Displays markdown tables directly on the page
    """
    try:
        # Get available meetings
        meetings = manager.get_available_meetings(limit=50)

        # Initialize template variables
        context = {
            'meetings': meetings,
            'selected_meeting': manager.current_meeting,
            'total_docs': len(manager.documents_df) if manager.documents_df is not None else 0,
            'filter_options': None,
            'filter_options_text': '',
            'current_filter': '',
            'filtered_count': None,
            'result_table': None,
            'error': None,
            'success': None
        }

        # Handle form submissions
        if request.method == 'POST':
            action = request.form.get('action')

            if action == 'select_meeting':
                select_meeting(request, manager, context)
            elif action == 'apply_filter':
                meeting = request.form.get('meeting')
                if meeting and meeting != manager.current_meeting:
                    select_meeting(request, manager, context)
                elif manager.current_meeting:
                    context['selected_meeting'] = manager.current_meeting
                    context['total_docs'] = len(manager.documents_df) if manager.documents_df is not None else 0
                filter_str = request.form.get('filter', '').strip()
                context['current_filter'] = filter_str

                if filter_str:
                    try:
                        logger.info(f"Applying filter: {filter_str}")
                        manager.filter_params = filter_str
                        # Apply boolean or simple filter
                        if any(op in filter_str for op in ['&', '|', '~']):
                            filtered_docs = manager.apply_boolean_filters(filter_str)
                        else:
                            filtered_docs = manager.apply_filters_simple_fallback(filter_str)

                        manager.filtered_documents = get_sorted_df(filtered_docs)
                        context['filtered_count'] = len(filtered_docs)

                        if not filtered_docs.empty:
                            # Generate markdown table
                            markdown_table = manager.create_contribution_table(
                                filtered_docs,
                                table_title="Filtered Contributions"
                            )
                            context['result_table'] = markdown_table
                            context['success'] = f'Filter applied: {len(filtered_docs)} documents found'
                        else:
                            context['error'] = 'No documents match the filter criteria'
                    except Exception as e:
                        logger.error(f"Error applying filter: {str(e)}")
                        context['error'] = f'Filter error: {str(e)}'
                else:
                    context['error'] = 'Please enter a filter expression'

        # Get filter options if meeting is selected
        if manager.current_meeting and manager.documents_df is not None:
            try:
                options = manager.get_filter_options()
                context['filter_options'] = options

                # Format filter options as text (same layout as the GUI)
                options_text = []

                # Agenda items with descriptions - show all of them
                agenda_items = options.get('agenda', [])
                if agenda_items:
                    options_text.append("agenda:\tagenda_desc:")
                    for ai in agenda_items:
                        rows = manager.documents_df.loc[manager.documents_df['Agenda item'] == ai]
                        if not rows.empty:
                            desc = rows.iloc[0].get('Agenda item description', '')
                            options_text.append(f"{ai} \t {desc}")

                # Other filter options
                for key, vals in options.items():
                    if 'agenda' in key:
                        continue
                    options_text.append(f"\n{key}:")
                    if key == 'source' and vals:
                        # Split combined source cells into individual companies
                        all_sources = []
                        for v in vals:
                            all_sources.extend(part.strip() for part in v.split(','))
                        vals = sorted(set(s for s in all_sources if s))
                    elif vals:
                        vals = sorted(set(str(v).strip() for v in vals if str(v).strip()))

                    if vals:
                        # Show every available value - the panel is scrollable
                        options_text.append("  " + ", ".join(str(v) for v in vals))
                    else:
                        options_text.append("  (none)")

                context['filter_options_text'] = "\n".join(options_text)
            except Exception as e:
                logger.error(f"Error getting filter options: {str(e)}")

        return render_template_string(HTML_TEMPLATE, **context)

    except Exception as e:
        logger.error(f"Error in webui: {str(e)}")
        logger.error(traceback.format_exc())
        return render_template_string(HTML_TEMPLATE, 
            meetings=[], 
            error=f"Application error: {str(e)}",
            selected_meeting=None,
            total_docs=0,
            filter_options=None,
            filter_options_text='',
            current_filter='',
            filtered_count=None,
            result_table=None,
            success=None
        )

if __name__ == '__main__':
    print("\n" + "="*70)
    print("  3GPP SA3 Document Manager - REST API Server with Web UI")
    print("  Version 1.2 (CSP-Compliant)")
    print("="*70)
    print("\nStarting server on http://localhost:5000")
    print("\nAvailable endpoints:")
    print("  GET  /          - Web UI (browser interface)")
    print("  GET  /webui     - Web UI (browser interface)")
    print("  GET  /health    - Health check")
    print("  GET  /api/status - Machine-readable status manifest")
    print("  GET  /meetings  - List available meetings (API)")
    print("  POST /table     - Generate markdown table (API)")
    print("  GET  /filter_options - Get filter options (API)")
    print("\n" + "="*70 + "\n")

    app.run(host='127.0.0.1', port=5000, debug=True)
