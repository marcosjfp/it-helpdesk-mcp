"""MCP server: lets an AI assistant use the helpdesk through a fixed set of tools."""
import os
from pathlib import Path
from typing import Literal

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

from helpdesk import Helpdesk

Priority = Literal["low", "normal", "high", "urgent"]
Status = Literal["open", "in_progress", "escalated", "resolved"]

desk = Helpdesk(os.environ.get("HELPDESK_DB", Path(__file__).with_name("helpdesk.db")))
mcp = MCPServer("it-helpdesk")


def run(action, *args):
    """Pass helpdesk errors on in words, so the assistant can correct itself."""
    try:
        return action(*args)
    except ValueError as error:
        raise ToolError(str(error)) from error


@mcp.tool()
def create_ticket(title: str, requester: str, priority: Priority = "normal") -> dict:
    """Log a new IT support ticket. Search the knowledge base first."""
    return run(desk.create_ticket, title, requester, priority)


@mcp.tool()
def list_tickets(status: Status | None = None) -> list[dict]:
    """List tickets, most urgent first. Without a status, lists all unresolved ones."""
    return run(desk.list_tickets, status)


@mcp.tool()
def get_ticket(ticket_id: int) -> dict:
    """Show one ticket with its full history of notes."""
    return run(desk.get_ticket, ticket_id)


@mcp.tool()
def update_ticket(ticket_id: int, status: Status, note: str) -> dict:
    """Change a ticket's status. The note must say what was done or why it was escalated."""
    return run(desk.update_ticket, ticket_id, status, note)


@mcp.tool()
def search_knowledge_base(query: str) -> list[dict]:
    """Find support articles that match a problem."""
    return run(desk.search_articles, query)


@mcp.tool()
def list_laptops(only_free: bool = False) -> list[dict]:
    """Show the laptop inventory and who has each one."""
    return run(desk.list_laptops, only_free)


@mcp.tool()
def onboard_new_hire(person: str, laptop_tag: str) -> dict:
    """Assign a free laptop to a new hire and open the standard onboarding tickets."""
    return run(desk.onboard, person, laptop_tag)


if __name__ == "__main__":
    mcp.run()
