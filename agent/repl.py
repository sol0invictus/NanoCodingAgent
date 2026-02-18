"""Terminal REPL — readline history, slash commands, conversation loop."""

import os
import sys
import readline  # noqa: F401 — importing enables arrow-key / history navigation

import anthropic

from .loop import BOLD, CYAN, GREEN, RED, DIM, RESET, run_agent_loop

SLASH_COMMANDS = {
    "/clear": "Clear conversation history",
    "/exit":  "Exit the agent",
    "/help":  "Show available slash commands",
}


def _print_help() -> None:
    print(f"\n{BOLD}Slash commands:{RESET}")
    for cmd, desc in SLASH_COMMANDS.items():
        print(f"  {CYAN}{cmd:<10}{RESET}  {desc}")
    print()


def main() -> None:
    api_key = os.environ.get("ANTHROPIC_API_KEY")
    if not api_key:
        print(f"{RED}Error:{RESET} ANTHROPIC_API_KEY environment variable is not set.", file=sys.stderr)
        sys.exit(1)

    client = anthropic.Anthropic(api_key=api_key)
    messages: list = []

    print(f"{BOLD}{CYAN}nano_coding_agent{RESET}  {DIM}(type /help for commands){RESET}")
    print(f"{DIM}cwd: {os.getcwd()}{RESET}\n")

    while True:
        try:
            user_input = input(f"{BOLD}{GREEN}you>{RESET} ").strip()
        except (KeyboardInterrupt, EOFError):
            print(f"\n{DIM}bye{RESET}")
            break

        if not user_input:
            continue

        # ── Slash commands ────────────────────────────────────────────────────
        if user_input.startswith("/"):
            cmd = user_input.lower()
            if cmd in {"/exit", "/quit"}:
                print(f"{DIM}bye{RESET}")
                break
            elif cmd == "/clear":
                messages.clear()
                print(f"{DIM}Conversation history cleared.{RESET}\n")
            elif cmd == "/help":
                _print_help()
            else:
                print(f"{RED}Unknown command:{RESET} {user_input}  (try /help)\n")
            continue

        if user_input.lower() in {"exit", "quit"}:
            print(f"{DIM}bye{RESET}")
            break

        messages.append({"role": "user", "content": user_input})

        try:
            reply = run_agent_loop(client, messages)
        except anthropic.APIError as exc:
            print(f"\n{RED}API error:{RESET} {exc}\n", file=sys.stderr)
            messages.pop()
            continue

        messages.append({"role": "assistant", "content": reply})
