# SA3 Document Manager

A Flask REST API and small web UI around `SA3DocumentManager`, which talks to
the 3GPP FTP server to list meetings, download the meeting index, filter TDocs,
build contribution tables, and download documents.

The interactive Tkinter GUI (`sa3_document_manager_gui.py`) and the MCP server
(`sa3_document_manager_mcp_server.py`) are separate entry points.

## Run

```bash
nix develop
python sa3_document_manager_api.py
# or
gunicorn --bind 127.0.0.1:5000 wsgi:app
```

The server writes downloaded meeting indexes and documents relative to the
current working directory, so run it from a writable directory.

## Nix

```bash
nix build .#default
nix flake check
```

The package installs the app under `$out/share/sa3-document-manager` and
`$out/bin/sa3-document-manager`, a gunicorn wrapper with that directory on
`PYTHONPATH`. Set the working directory to a writable state directory, for
example:

```bash
cd /var/www/sa3_document_manager
/run/current-system/sw/bin/sa3-document-manager --bind 0.0.0.0:5000 wsgi:app
```

## Endpoints

- `GET /` or `/webui` — web UI
- `GET /health` — health check
- `GET /api/status` — machine-readable manifest: version, cached index count and
  newest index timestamp, capabilities, and links. It never contacts the FTP
  server.
- `GET /meetings` — available meetings
- `GET /filter_options` — filter options
- `POST /table` — build a contribution table

## Tests

```bash
nix develop --command python -m unittest discover -s tests
```

## Requirements

Python 3.13, Flask, Flask-CORS, pandas, openpyxl, requests, and gunicorn.
