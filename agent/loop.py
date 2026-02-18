"""Streaming agentic loop — drives tool-use cycles until end_turn."""

import anthropic

from .tools import TOOLS, execute_tool

# ── ANSI colours ──────────────────────────────────────────────────────────────
BOLD   = "\033[1m"
CYAN   = "\033[36m"
GREEN  = "\033[32m"
YELLOW = "\033[33m"
RED    = "\033[31m"
DIM    = "\033[2m"
RESET  = "\033[0m"

SYSTEM_PROMPT = (
    "You are a concise coding assistant with access to the user's filesystem and shell. "
    "The working directory is the directory where this script was launched. "
    "Use the provided tools to read files, write files, and run commands as needed. "
    "Be brief and direct in your responses."
)

MODEL = "claude-sonnet-4-6"


def run_agent_loop(client: anthropic.Anthropic, messages: list) -> str:
    """Stream the response, execute any tool calls, and loop until end_turn.

    Prints streamed text inline. Returns the final assistant text so the
    caller can append it to the conversation history.
    """
    while True:
        final_text_parts = []
        tool_uses = []

        print(f"\n{BOLD}{CYAN}agent>{RESET} ", end="", flush=True)

        with client.messages.stream(
            model=MODEL,
            max_tokens=8096,
            system=SYSTEM_PROMPT,
            tools=TOOLS,
            messages=messages,
        ) as stream:
            for text in stream.text_stream:
                print(text, end="", flush=True)
                final_text_parts.append(text)

            final_message = stream.get_final_message()

        # Collect tool_use blocks from the final message
        for block in final_message.content:
            if block.type == "tool_use":
                tool_uses.append(block)

        final_text = "".join(final_text_parts)

        if final_message.stop_reason == "end_turn" or not tool_uses:
            print("\n")  # newline after streamed response
            return final_text

        # ── Execute tools ─────────────────────────────────────────────────────
        print()  # newline after any streamed preamble text
        tool_results = []
        for tool_use in tool_uses:
            print(f"  {YELLOW}[tool]{RESET} {BOLD}{tool_use.name}{RESET}({_fmt_input(tool_use.input)})")
            result = execute_tool(tool_use.name, tool_use.input)
            short = result[:200] + "…" if len(result) > 200 else result
            print(f"  {DIM}→ {short}{RESET}")
            tool_results.append({
                "type": "tool_result",
                "tool_use_id": tool_use.id,
                "content": result,
            })

        # Append assistant turn + tool results, then loop
        messages.append({"role": "assistant", "content": final_message.content})
        messages.append({"role": "user", "content": tool_results})

        # Print the "agent>" prefix for the next streamed response
        print(f"\n{BOLD}{CYAN}agent>{RESET} ", end="", flush=True)


def _fmt_input(inp: dict) -> str:
    parts = []
    for k, v in inp.items():
        v_str = str(v)
        if len(v_str) > 60:
            v_str = v_str[:57] + "…"
        parts.append(f"{k}={repr(v_str)}")
    return ", ".join(parts)
