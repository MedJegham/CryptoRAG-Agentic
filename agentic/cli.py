"""Command-line interface.

    python -m agentic.cli "Quel est le rôle du Proof of Work dans Bitcoin ?"
    python -m agentic.cli --chat              # conversation with memory
    python -m agentic.cli --agents doc_agent "..."   # restrict the available agents
"""

from __future__ import annotations

import argparse
import sys

from agentic import config
from agentic.agents import AGENT_LABELS
from agentic.runner import ask, new_thread_id


def show(result: dict, verbose: bool) -> None:
    print("\n" + result["answer"])
    if result["sources"]:
        print("\nSources :")
        for s in result["sources"]:
            where = s.get("location") or s.get("url") or s.get("query") or ""
            print(f"  [{s['id']}] {s['title']} - {where}")
    u = result["usage"]
    print(f"\n[{result['status']}] agents: {', '.join(AGENT_LABELS[a] for a in result['agents_used']) or '-'}"
          f" | {result['latency_s']} s | {u['llm_calls']} appels LLM | "
          f"{u['input_tokens']} tokens in / {u['output_tokens']} out")
    if verbose:
        for e in result["trace"]:
            details = {k: v for k, v in e.items() if k not in ("node", "type", "t")}
            print(f"  - {e['node']:<14} {e['type']:<12} {str(details)[:220]}")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("question", nargs="?")
    parser.add_argument("--chat", action="store_true")
    parser.add_argument("--agents", nargs="+", choices=config.AGENTS)
    parser.add_argument("-v", "--verbose", action="store_true")
    args = parser.parse_args()
    thread = new_thread_id()
    if args.question:
        show(ask(args.question, thread, args.agents), args.verbose)
    if args.chat:
        print("Conversation (ligne vide pour quitter)")
        while True:
            question = input("\nVous > ").strip()
            if not question:
                break
            show(ask(question, thread, args.agents), args.verbose)
    return 0


if __name__ == "__main__":
    sys.exit(main())
