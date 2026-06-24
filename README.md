# Inventory MCP Server

A simple test MCP server that exposes tools for reading and editing a homeware shop inventory CSV file.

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

Generate a strong bearer token:

```powershell
python -c "import secrets; print(secrets.token_urlsafe(32))"
```

Set the token before starting the server.

From PowerShell:

```powershell
$env:MCP_BEARER_TOKEN="replace-with-generated-token"
.\.venv\Scripts\python.exe mcp-inventory-service.py
```

From Git Bash:

```bash
export MCP_BEARER_TOKEN="replace-with-generated-token"
./.venv/Scripts/python.exe mcp-inventory-service.py
```

The server listens on all network interfaces on port `8000`.

The MCP endpoint is:

```text
http://localhost:8000/mcp
```

Configure the connected AI agent to send the token on every MCP request:

```http
Authorization: Bearer replace-with-generated-token
```

Requests with a missing or invalid token receive `401 Unauthorized`. Do not commit the token or place it directly in the Python source.

For an AI agent on another machine, use this machine's IPv4 address instead of `localhost`:

```text
http://YOUR_SERVER_IP:8000/mcp
```

On Windows, find the IPv4 address with:

```bash
ipconfig
```

## Available Tools

- `read_row` - Search products by name/ID, category, and stock status.
- `add_row` - Register a validated product and prevent duplicate names.
- `update_row` - Edit product details or stock using `set`, `increase`, or `decrease` with a non-negative quantity.
- `delete_row` - Discontinue a product by name/ID. In-stock products require `force=True`.

Tool results include stock status and total inventory value. The default low stock threshold is 10 units and can be changed per `read_row` request.

Product lookup tolerates shortened names, simple plurals, and omitted parenthetical details. For example, `Ceramic Dinner Sets` matches `Ceramic Dinner Set (24 Pieces)`.

## Remote Access Notes

- Make sure both machines are on the same network.
- Allow inbound traffic to port `8000` in Windows Firewall.
- Use HTTPS through a reverse proxy when the MCP connection leaves a trusted local network. Bearer tokens sent over plain HTTP can be intercepted.
