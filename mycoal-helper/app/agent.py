"""Real agent: Claude with tool calling. Returns (answer, trace)."""
import os

from .tools import TOOLS, execute_tool

MAX_STEPS = 8


def run_claude(message: str, tables: dict, system_text: str) -> tuple[str, list]:
    import anthropic  # imported here so the mock mode works without the package

    client = anthropic.Anthropic()
    model = os.getenv("ANTHROPIC_MODEL", "claude-sonnet-5-5")
    system = [{"type": "text", "text": system_text, "cache_control": {"type": "ephemeral"}}]
    messages = [{"role": "user", "content": message}]
    trace = []

    for _ in range(MAX_STEPS):
        resp = client.messages.create(
            model=model, max_tokens=1500, system=system, tools=TOOLS, messages=messages
        )
        if resp.stop_reason != "tool_use":
            text = "".join(b.text for b in resp.content if b.type == "text")
            return text, trace
        messages.append({"role": "assistant", "content": resp.content})
        results = []
        for block in resp.content:
            if block.type != "tool_use":
                continue
            out = execute_tool(block.name, block.input, tables, message)
            trace.append({"tool": block.name, "input": block.input, "output": out[:1500]})
            results.append({"type": "tool_result", "tool_use_id": block.id, "content": out})
        messages.append({"role": "user", "content": results})
    return "I could not finish this request. Please rephrase it.", trace
