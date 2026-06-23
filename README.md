# Inventory MCP Server

A simple MCP server that exposes tools for reading and editing a homeware shop inventory CSV file.

## Files

- `mcp-inventory-service.py` - MCP server and inventory tools.
- `homeware_shop_inventory_dataset.csv` - Inventory data store.
- `requirements.txt` - Python dependency list.

## Setup

From Git Bash:

```bash
cd /your-path/sample-mcp-server
python -m venv .venv
./.venv/Scripts/python.exe -m pip install -r requirements.txt
```

From PowerShell:

```powershell
cd your-path\sample-mcp-server
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

## Run the Server

The server is configured to listen on all network interfaces on port `8000`:

```python
mcp = FastMCP('Inventory Service', host='0.0.0.0', port=8000)
```

Start it from Git Bash:

```bash
cd /your-path/sample-mcp-server
./.venv/Scripts/python.exe mcp-inventory-service.py
```

The MCP endpoint is:

```text
http://localhost:8000/mcp
```

For an AI agent on another machine, use this machine's IPv4 address instead of `localhost`:

```text
http://YOUR_SERVER_IP:8000/mcp
```

On Windows, find the IPv4 address with:

```bash
ipconfig
```

## Available Tools

- `read_row` - Read one inventory item by ID.
- `add_row` - Add a new inventory item.
- `update_row` - Update an existing item. Omitted fields are left unchanged.
- `delete_row` - Delete an inventory item by ID.

## Remote Access Notes

- Make sure both machines are on the same network.
- Allow inbound traffic to port `8000` in Windows Firewall.
- Do not expose this server directly to the public internet without authentication or a secure tunnel, because the tools can modify inventory data.
