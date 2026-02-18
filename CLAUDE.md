# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Running the agent

```bash
pip install -r requirements.txt
export ANTHROPIC_API_KEY=sk-ant-...
python main.py
```

## Architecture

```
nano_coding_agent/
├── main.py            # thin entrypoint
└── agent/
    ├── tools.py       # tool schemas + implementations
    ├── loop.py        # streaming agentic loop + ANSI constants
    └── repl.py        # REPL, readline, slash commands
```

**Data flow:**

```
repl.py: main()
  │  builds messages list, handles slash commands
  │
  └─► loop.py: run_agent_loop(client, messages)
        │  streams response token-by-token via client.messages.stream()
        │  calls stream.get_final_message() to inspect stop_reason + content blocks
        │
        ├─ stop_reason == end_turn → return final text to repl
        │
        └─ tool_use blocks found →
              tools.py: execute_tool(name, input)
                └─ read_file / write_file / run_command
              append assistant turn + tool_results to messages
              loop again (next stream call)
```

**Key design decisions:**
- `messages` is a plain list mutated in place throughout the loop. Mid-loop, the assistant turn is appended as `final_message.content` (raw content blocks, required by the API). After the final reply returns to `repl.py`, it is stored as a plain string.
- Streaming: `client.messages.stream()` prints text tokens inline. `get_final_message()` is called once after the stream closes to get `stop_reason` and tool_use blocks — this avoids re-printing and keeps tool handling synchronous.
- `readline` is activated by import alone; no further configuration needed for arrow-key navigation and per-session history.
- A failed API call pops the last user message so `messages` stays in a valid alternating state.

## Adding a new tool

1. Add the JSON schema to the `TOOLS` list in [agent/tools.py](agent/tools.py).
2. Implement the Python function there (always return a string; surface errors as strings, not exceptions).
3. Add a dispatch branch in `execute_tool()`.

## Slash commands

Handled in [agent/repl.py](agent/repl.py) before any message is sent to the API:

| Command  | Effect                        |
|----------|-------------------------------|
| `/clear` | Reset conversation history    |
| `/help`  | List available commands       |
| `/exit`  | Quit                          |
