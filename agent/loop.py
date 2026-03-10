"""Streaming agentic loop — drives tool-use cycles until end_turn."""

import json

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
    "You are an autonomous coding agent with access to the user's filesystem and shell. "
    "The working directory is the directory where this script was launched. "
    "When given a task: plan your steps, then execute them one by one using tools—"
    "reading files, writing code, running commands, and iterating based on results. "
    "Work autonomously until the task is fully complete, then call task_complete. "
    "Be concise."
)

DEFAULT_MODEL    = "claude-sonnet-4-6"
DEFAULT_PROVIDER = "anthropic"

# TOOLS in OpenAI function-calling format (for Nova)
NOVA_TOOLS = [
    {
        "type": "function",
        "function": {
            "name": t["name"],
            "description": t["description"],
            "parameters": t["input_schema"],
        },
    }
    for t in TOOLS
]


def run_agent_loop(client, messages: list, model: str = DEFAULT_MODEL, provider: str = DEFAULT_PROVIDER) -> str:
    """Dispatch to the appropriate provider loop and return the final assistant text."""
    if provider == "nova":
        return _run_nova_loop(client, messages, model)
    return _run_anthropic_loop(client, messages, model)


# ── Anthropic loop ─────────────────────────────────────────────────────────────

def _run_anthropic_loop(client: anthropic.Anthropic, messages: list, model: str) -> str:
    while True:
        final_text_parts = []
        tool_uses = []

        print(f"\n{BOLD}{CYAN}agent>{RESET} ", end="", flush=True)

        with client.messages.stream(
            model=model,
            max_tokens=8096,
            system=SYSTEM_PROMPT,
            tools=TOOLS,
            messages=messages,
        ) as stream:
            for text in stream.text_stream:
                print(text, end="", flush=True)
                final_text_parts.append(text)

            final_message = stream.get_final_message()

        for block in final_message.content:
            if block.type == "tool_use":
                tool_uses.append(block)

        final_text = "".join(final_text_parts)

        if not tool_uses:
            print("\n")
            return final_text

        print()
        tool_results = []
        task_done = False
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
            if tool_use.name == "task_complete":
                task_done = True

        messages.append({"role": "assistant", "content": final_message.content})
        messages.append({"role": "user", "content": tool_results})

        if task_done:
            print()
            return final_text

        print(f"\n{BOLD}{CYAN}agent>{RESET} ", end="", flush=True)


# ── Nova loop (OpenAI-compatible) ──────────────────────────────────────────────

def _run_nova_loop(client, messages: list, model: str) -> str:
    while True:
        final_text_parts = []
        tool_calls_acc: dict[int, dict] = {}  # chunk index → accumulated call
        finish_reason = None

        print(f"\n{BOLD}{CYAN}agent>{RESET} ", end="", flush=True)

        # Nova uses system as the first message in the list
        nova_messages = [{"role": "system", "content": SYSTEM_PROMPT}] + messages

        stream = client.chat.completions.create(
            model=model,
            messages=nova_messages,
            tools=NOVA_TOOLS,
            stream=True,
        )

        for chunk in stream:
            if not chunk.choices:
                continue
            choice = chunk.choices[0]
            finish_reason = choice.finish_reason or finish_reason
            delta = choice.delta

            if delta.content:
                print(delta.content, end="", flush=True)
                final_text_parts.append(delta.content)

            if delta.tool_calls:
                for tc in delta.tool_calls:
                    idx = tc.index
                    if idx not in tool_calls_acc:
                        tool_calls_acc[idx] = {"id": "", "name": "", "arguments": ""}
                    if tc.id:
                        tool_calls_acc[idx]["id"] = tc.id
                    if tc.function and tc.function.name:
                        tool_calls_acc[idx]["name"] = tc.function.name
                    if tc.function and tc.function.arguments:
                        tool_calls_acc[idx]["arguments"] += tc.function.arguments

        final_text = "".join(final_text_parts)

        if not tool_calls_acc:
            print("\n")
            return final_text

        # ── Execute tools ──────────────────────────────────────────────────────
        print()
        assistant_tool_calls = []
        tool_messages = []
        task_done = False

        for idx in sorted(tool_calls_acc):
            tc = tool_calls_acc[idx]
            tool_input = json.loads(tc["arguments"])
            print(f"  {YELLOW}[tool]{RESET} {BOLD}{tc['name']}{RESET}({_fmt_input(tool_input)})")
            result = execute_tool(tc["name"], tool_input)
            short = result[:200] + "…" if len(result) > 200 else result
            print(f"  {DIM}→ {short}{RESET}")

            assistant_tool_calls.append({
                "id": tc["id"],
                "type": "function",
                "function": {"name": tc["name"], "arguments": tc["arguments"]},
            })
            tool_messages.append({
                "role": "tool",
                "tool_call_id": tc["id"],
                "content": result,
            })
            if tc["name"] == "task_complete":
                task_done = True

        messages.append({
            "role": "assistant",
            "content": final_text or None,
            "tool_calls": assistant_tool_calls,
        })
        for tm in tool_messages:
            messages.append(tm)

        if task_done:
            print()
            return final_text

        print(f"\n{BOLD}{CYAN}agent>{RESET} ", end="", flush=True)


def _fmt_input(inp: dict) -> str:
    parts = []
    for k, v in inp.items():
        v_str = str(v)
        if len(v_str) > 60:
            v_str = v_str[:57] + "…"
        parts.append(f"{k}={repr(v_str)}")
    return ", ".join(parts)
