#!/usr/bin/env python3
"""nano_coding_agent — a minimalist Claude-powered coding agent."""

import os
import subprocess
import sys
from pathlib import Path

import anthropic

# ── ANSI colours ──────────────────────────────────────────────────────────────
BOLD  = "\033[1m"
CYAN  = "\033[36m"
GREEN = "\033[32m"
YELLOW = "\033[33m"
RED   = "\033[31m"
DIM   = "\033[2m"
RESET = "\033[0m"

# ── Tool schemas ──────────────────────────────────────────────────────────────
TOOLS = [
    {
        "name": "read_file",
        "description": "Read the contents of a file at the given path.",
        "input_schema": {
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "Path to the file to read."},
            },
            "required": ["path"],
        },
    },
    {
        "name": "write_file",
        "description": "Write content to a file, creating it (and any parent directories) if needed.",
        "input_schema": {
            "type": "object",
            "properties": {
                "path":    {"type": "string", "description": "Path to the file to write."},
                "content": {"type": "string", "description": "Content to write into the file."},
            },
            "required": ["path", "content"],
        },
    },
    {
        "name": "run_command",
        "description": "Run a shell command and return its stdout and stderr.",
        "input_schema": {
            "type": "object",
            "properties": {
                "command": {"type": "string", "description": "The shell command to execute."},
            },
            "required": ["command"],
        },
    },
]

SYSTEM_PROMPT = (
    "You are a concise coding assistant with access to the user's filesystem and shell. "
    "The working directory is the directory where this script was launched. "
    "Use the provided tools to read files, write files, and run commands as needed. "
    "Be brief and direct in your responses."
)

# ── Tool implementations ──────────────────────────────────────────────────────
def read_file(path: str) -> str:
    try:
        return Path(path).read_text(encoding="utf-8")
    except Exception as exc:
        return f"Error reading file: {exc}"


def write_file(path: str, content: str) -> str:
    try:
        p = Path(path)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content, encoding="utf-8")
        return f"Written {len(content)} bytes to {path}"
    except Exception as exc:
        return f"Error writing file: {exc}"


def run_command(command: str) -> str:
    try:
        result = subprocess.run(
            command,
            shell=True,
            capture_output=True,
            text=True,
            timeout=30,
        )
        output = ""
        if result.stdout:
            output += result.stdout
        if result.stderr:
            output += result.stderr
        if not output:
            output = f"(exit code {result.returncode})"
        return output.strip()
    except subprocess.TimeoutExpired:
        return "Error: command timed out after 30 seconds"
    except Exception as exc:
        return f"Error running command: {exc}"


def execute_tool(name: str, tool_input: dict) -> str:
    if name == "read_file":
        return read_file(tool_input["path"])
    if name == "write_file":
        return write_file(tool_input["path"], tool_input["content"])
    if name == "run_command":
        return run_command(tool_input["command"])
    return f"Unknown tool: {name}"


# ── Agentic loop ──────────────────────────────────────────────────────────────
def run_agent_loop(client: anthropic.Anthropic, messages: list) -> str:
    """Drive the tool-use loop until Claude returns a final text response."""
    while True:
        response = client.messages.create(
            model="claude-sonnet-4-6",
            max_tokens=8096,
            system=SYSTEM_PROMPT,
            tools=TOOLS,
            messages=messages,
        )

        # Collect any text content to return later
        text_parts = []
        tool_uses = []

        for block in response.content:
            if block.type == "text":
                text_parts.append(block.text)
            elif block.type == "tool_use":
                tool_uses.append(block)

        if response.stop_reason == "end_turn" or not tool_uses:
            return "\n".join(text_parts)

        # ── Execute tools and build the result message ────────────────────────
        print()  # blank line before tool output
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

        # Append assistant turn + tool results to history
        messages.append({"role": "assistant", "content": response.content})
        messages.append({"role": "user", "content": tool_results})


def _fmt_input(inp: dict) -> str:
    """Format tool input for compact display."""
    parts = []
    for k, v in inp.items():
        v_str = str(v)
        if len(v_str) > 60:
            v_str = v_str[:57] + "…"
        parts.append(f"{k}={repr(v_str)}")
    return ", ".join(parts)


# ── Main REPL ─────────────────────────────────────────────────────────────────
def main() -> None:
    api_key = os.environ.get("ANTHROPIC_API_KEY")
    if not api_key:
        print(f"{RED}Error:{RESET} ANTHROPIC_API_KEY environment variable is not set.", file=sys.stderr)
        sys.exit(1)

    client = anthropic.Anthropic(api_key=api_key)
    messages: list = []

    print(f"{BOLD}{CYAN}nano_coding_agent{RESET}  {DIM}(type 'exit' to quit){RESET}")
    print(f"{DIM}cwd: {os.getcwd()}{RESET}\n")

    while True:
        try:
            user_input = input(f"{BOLD}{GREEN}you>{RESET} ").strip()
        except (KeyboardInterrupt, EOFError):
            print(f"\n{DIM}bye{RESET}")
            break

        if not user_input:
            continue
        if user_input.lower() in {"exit", "quit"}:
            print(f"{DIM}bye{RESET}")
            break

        messages.append({"role": "user", "content": user_input})

        try:
            reply = run_agent_loop(client, messages)
        except anthropic.APIError as exc:
            print(f"{RED}API error:{RESET} {exc}", file=sys.stderr)
            # Remove the failed user message so the loop stays consistent
            messages.pop()
            continue

        print(f"\n{BOLD}{CYAN}agent>{RESET} {reply}\n")
        messages.append({"role": "assistant", "content": reply})


if __name__ == "__main__":
    main()
