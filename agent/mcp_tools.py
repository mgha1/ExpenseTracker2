from __future__ import annotations

import json
import os
from typing import Any, Dict

from fastmcp import Client

MCP_SERVER_URL = os.getenv("MCP_SERVER_URL", "http://localhost:8001/mcp")


async def call_tool(name: str, arguments: Dict[str, Any] | None = None) -> Any:
    args = arguments or {}
    async with Client(MCP_SERVER_URL) as client:
        result = await client.call_tool(name, args)

    if hasattr(result, "content") and result.content:
        first = result.content[0]
        text = getattr(first, "text", None)
        if text:
            try:
                return json.loads(text)
            except json.JSONDecodeError:
                return text
    return result


async def add_expense(
    category: str,
    amount: float,
    date: str | None = None,
    description: str = "Added by agent",
) -> Any:
    return await call_tool(
        "add_expense",
        {
            "category": category,
            "amount": amount,
            "date": date,
            "description": description,
        },
    )


async def list_expenses() -> Any:
    return await call_tool("list_expenses", {})


async def get_summary() -> Any:
    return await call_tool("get_summary", {})


async def find_largest_spend() -> Any:
    return await call_tool("find_largest_spend", {})


async def categorize_expense(text: str) -> Any:
    return await call_tool("categorize_expense", {"text": text})
