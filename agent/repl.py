"""Terminal REPL — readline history, slash commands, conversation loop."""

import os
import sys
import readline  # noqa: F401 — importing enables arrow-key / history navigation

import anthropic
from openai import OpenAI

from .loop import BOLD, CYAN, GREEN, RED, DIM, RESET, DEFAULT_MODEL, DEFAULT_PROVIDER, run_agent_loop

NOVA_BASE_URL = "https://api.nova.amazon.com/v1"

# Supported models: model-id → {provider, display name}
SUPPORTED_MODELS: dict[str, dict] = {
    "claude-sonnet-4-6": {"provider": "anthropic", "display": "Claude Sonnet 4.6"},
    "nova-2-lite-v1":    {"provider": "nova",      "display": "Amazon Nova 2 Lite"},
    "nova-premier-v1":   {"provider": "nova",      "display": "Amazon Nova Premier"},
    "nova-pro-v1":       {"provider": "nova",      "display": "Amazon Nova Pro"},
    "nova-lite-v1":      {"provider": "nova",      "display": "Amazon Nova Lite"},
    "nova-micro-v1":     {"provider": "nova",      "display": "Amazon Nova Micro"},
}

SLASH_COMMANDS = {
    "/clear": "Clear conversation history",
    "/exit":  "Exit the agent",
    "/help":  "Show available slash commands",
    "/model": "Show or switch model  (e.g. /model nova-2-lite-v1)",
}


def _make_client(provider: str):
    """Create the appropriate API client for the given provider."""
    if provider == "nova":
        nova_key = os.environ.get("NOVA_API_KEY")
        if not nova_key:
            print(f"{RED}Error:{RESET} NOVA_API_KEY environment variable is not set.", file=sys.stderr)
            return None
        return OpenAI(api_key=nova_key, base_url=NOVA_BASE_URL)

    api_key = os.environ.get("ANTHROPIC_API_KEY")
    if not api_key:
        print(f"{RED}Error:{RESET} ANTHROPIC_API_KEY environment variable is not set.", file=sys.stderr)
        return None
    return anthropic.Anthropic(api_key=api_key)


def _print_help() -> None:
    print(f"\n{BOLD}Slash commands:{RESET}")
    for cmd, desc in SLASH_COMMANDS.items():
        print(f"  {CYAN}{cmd:<10}{RESET}  {desc}")
    print()


def _print_models(current_model: str) -> None:
    print(f"\n{BOLD}Available models:{RESET}")
    for model_id, info in SUPPORTED_MODELS.items():
        marker = f"{GREEN}*{RESET}" if model_id == current_model else " "
        print(f"  {marker} {CYAN}{model_id:<22}{RESET}  {info['display']}")
    print()


def main() -> None:
    # Allow overriding the startup model via NANO_MODEL env var
    env_model = os.environ.get("NANO_MODEL", "").strip()
    if env_model:
        if env_model not in SUPPORTED_MODELS:
            print(f"{RED}Error:{RESET} Unknown model in NANO_MODEL: {env_model}", file=sys.stderr)
            print(f"Supported: {', '.join(SUPPORTED_MODELS)}", file=sys.stderr)
            sys.exit(1)
        current_model    = env_model
        current_provider = SUPPORTED_MODELS[env_model]["provider"]
    else:
        current_model    = DEFAULT_MODEL
        current_provider = DEFAULT_PROVIDER

    client = _make_client(current_provider)
    if client is None:
        sys.exit(1)

    messages: list = []

    print(f"{BOLD}{CYAN}nano_coding_agent{RESET}  {DIM}(type /help for commands){RESET}")
    print(f"{DIM}model: {current_model}  |  cwd: {os.getcwd()}{RESET}\n")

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
            parts = user_input.split(maxsplit=1)
            cmd   = parts[0].lower()

            if cmd in {"/exit", "/quit"}:
                print(f"{DIM}bye{RESET}")
                break

            elif cmd == "/clear":
                messages.clear()
                print(f"{DIM}Conversation history cleared.{RESET}\n")

            elif cmd == "/help":
                _print_help()

            elif cmd == "/model":
                if len(parts) == 1:
                    # Show current model and list
                    _print_models(current_model)
                else:
                    new_model = parts[1].strip()
                    if new_model not in SUPPORTED_MODELS:
                        print(f"{RED}Unknown model:{RESET} {new_model}")
                        _print_models(current_model)
                    else:
                        new_provider = SUPPORTED_MODELS[new_model]["provider"]
                        new_client = _make_client(new_provider)
                        if new_client is None:
                            pass  # error already printed
                        else:
                            if new_provider != current_provider and messages:
                                messages.clear()
                                print(f"{DIM}Conversation history cleared (provider changed).{RESET}")
                            current_model    = new_model
                            current_provider = new_provider
                            client           = new_client
                            print(f"{DIM}Switched to {SUPPORTED_MODELS[new_model]['display']}.{RESET}\n")

            else:
                print(f"{RED}Unknown command:{RESET} {user_input}  (try /help)\n")

            continue

        if user_input.lower() in {"exit", "quit"}:
            print(f"{DIM}bye{RESET}")
            break

        messages.append({"role": "user", "content": user_input})

        try:
            reply = run_agent_loop(client, messages, model=current_model, provider=current_provider)
        except Exception as exc:
            print(f"\n{RED}API error:{RESET} {exc}\n", file=sys.stderr)
            messages.pop()
            continue

        messages.append({"role": "assistant", "content": reply})
