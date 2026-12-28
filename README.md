# IT Helpdesk MCP Server

Run a small IT helpdesk by talking to an AI assistant. This [Model Context Protocol](https://modelcontextprotocol.io) (MCP) server gives Claude, or any other MCP client, seven tools to log and update tickets, search support articles, check laptop stock and onboard new hires.

Built with Python and SQLite. It is a demo project: the data is made up and stays in a file on your computer.

## See it work

> **You:** Onboard Sara Byrne with a free MacBook, then show me the open tickets.

The assistant checks which laptops are free, assigns one and opens the standard tickets:

> Sara Byrne is onboarded with **LT-001, a MacBook Air 13**.
>
> | # | Open ticket | Priority |
> |---|---|---|
> | 1 | Create user account and email | Normal |
> | 2 | Add to the right groups and apps | Normal |
> | 3 | Turn on multi-factor authentication | Normal |
> | 4 | Hand over laptop and test sign-in | Normal |
> | 5 | Run the IT orientation | Normal |

More to try:

- "Tom can't sign in and has a client call in ten minutes. Log it as urgent."
- "My Wi-Fi keeps dropping. Is there an article about that?"
- "Resolve ticket 1. The account is created."
- "Who has which laptop?"

## Quick start

You need Python 3.11 or later. These commands are for Mac and Linux.

```bash
git clone https://github.com/marcosjfp/it-helpdesk-mcp.git
cd it-helpdesk-mcp
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python -m pytest
```

### Connect it to Claude Desktop

1. Open **Settings → Developer → Edit Config**.
2. Add the server, replacing `/FULL/PATH` with the folder you cloned into. If you already have an `mcpServers` section, add only the `it-helpdesk` entry to it.

   ```json
   {
     "mcpServers": {
       "it-helpdesk": {
         "command": "/FULL/PATH/it-helpdesk-mcp/.venv/bin/python",
         "args": ["/FULL/PATH/it-helpdesk-mcp/server.py"]
       }
     }
   }
   ```

3. Quit Claude Desktop completely and reopen it.

Other MCP clients that can start a local (stdio) server need the same command and argument.

## Tools

| Tool | What it does | Inputs |
|---|---|---|
| `create_ticket` | Logs a ticket | `title`, `requester`, `priority` (optional) |
| `list_tickets` | Lists tickets, most urgent first; unresolved ones by default | `status` (optional) |
| `get_ticket` | Shows one ticket with its notes | `ticket_id` |
| `update_ticket` | Changes a ticket's status and records why | `ticket_id`, `status`, `note` |
| `search_knowledge_base` | Finds matching support articles, best match first | `query` |
| `list_laptops` | Shows the laptops and who has them | `only_free` (optional) |
| `onboard_new_hire` | Assigns a laptop and opens the five standard tickets | `person`, `laptop_tag` |

**Priorities:** `low`, `normal`, `high`, `urgent`<br>
**Statuses:** `open`, `in_progress`, `escalated`, `resolved`

## How it works

```mermaid
flowchart TD
    A[AI assistant] <-->|MCP over stdio| B[server.py<br>the seven tools]
    B <--> C[helpdesk.py<br>rules and logic]
    C <--> D[(helpdesk.db<br>SQLite)]
```

`helpdesk.py` contains no MCP code, so the helpdesk can be tested without an AI. `server.py` only exposes it.

### Design choices

- **The assistant gets a fixed set of tools.** It has no direct database access, and none of the tools delete anything.
- **Every status change needs a note,** so there is always a record of what was done.
- **Onboarding is all or nothing.** If the laptop is taken or any step fails, nothing is saved and it is safe to try again.
- **Requests that arrive together are handled one at a time.** MCP clients can call several tools at once, and they all share one database connection.
- **Errors say what is wrong,** such as "Laptop LT-001 is already assigned to Sara Byrne", so the assistant can correct itself.
- **Search allows for how people type.** It ignores filler words and punctuation, and knows that "2FA" and "MFA" mean multi-factor authentication.

## Tests

```bash
.venv/bin/python -m pytest
```

- `test_helpdesk.py` covers the logic, including simultaneous requests and onboarding that fails partway.
- `test_server.py` starts the real server and calls it over MCP, as an assistant would.

## Your data

Tickets are saved in `helpdesk.db`, next to `server.py`. To keep them somewhere else, set the `HELPDESK_DB` environment variable to another file path. To go back to the sample data, stop the server and delete the file.

## Limits

- There is no login or permission check, so use it only on your own computer.
- Laptops can be assigned but not returned or swapped.
- Search matches words, not meaning, and knows only a few synonyms.

A production version would connect to a real ticketing system's API and check who is asking.

## License

[MIT](LICENSE)
