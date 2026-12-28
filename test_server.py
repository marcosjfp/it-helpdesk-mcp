"""Runs the real server and talks to it the way an AI assistant would."""
import asyncio
import os
import sys
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

SERVER = Path(__file__).with_name("server.py")
TOOLS = {"create_ticket", "list_tickets", "get_ticket", "update_ticket",
         "search_knowledge_base", "list_laptops", "onboard_new_hire"}


async def use_server(db):
    params = StdioServerParameters(command=sys.executable, args=[str(SERVER)],
                                   env={**os.environ, "HELPDESK_DB": str(db)})
    async with stdio_client(params) as (read, write), ClientSession(read, write) as client:
        await client.initialize()
        assert {tool.name for tool in (await client.list_tools()).tools} == TOOLS

        hired = await client.call_tool("onboard_new_hire", {"person": "Sara", "laptop_tag": "LT-001"})
        assert not hired.is_error

        taken = await client.call_tool("onboard_new_hire", {"person": "Tom", "laptop_tag": "LT-001"})
        assert taken.is_error
        assert "already assigned to Sara" in taken.content[0].text

        made = await asyncio.gather(*(
            client.call_tool("create_ticket", {"title": f"Ticket {n}", "requester": "Ana"})
            for n in range(60)))
        assert not any(result.is_error for result in made)


def test_server_end_to_end(tmp_path):
    asyncio.run(asyncio.wait_for(use_server(tmp_path / "test.db"), timeout=60))
