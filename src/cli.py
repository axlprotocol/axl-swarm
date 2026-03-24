"""CLI entry point for axl-swarm."""
import sys
import os
import json


def main():
    args = sys.argv[1:]
    if not args or args[0] in ("-h", "--help", "help"):
        print_help()
        return

    command = args[0]

    if command == "run":
        cmd_run(args[1:])
    elif command == "preview":
        cmd_preview(args[1:])
    elif command == "agents":
        cmd_agents(args[1:])
    elif command == "signal":
        cmd_signal(args[1:])
    elif command == "monitor":
        cmd_monitor(args[1:])
    elif command == "export":
        cmd_export(args[1:])
    else:
        print(f"Unknown command: {command}")
        print_help()


def cmd_run(args):
    """Run a deliberation."""
    from .config import Config
    from . import swarm

    if not args:
        print("Usage: axl-swarm run <seed.md> [--mode axl|english|compare] [--agents N] [--rounds N] [--model MODEL]")
        return

    seed_path = args[0]
    overrides = parse_flags(args[1:])

    config = Config.from_seed(seed_path, **overrides)

    if config.mode == "compare" or overrides.get("compare"):
        swarm.compare(config)
    else:
        result = swarm.run(config, side=config.mode)
        print(f"\n  Results saved to: {result['experiment_dir']}")
        print(f"  Posts: {result['posts']} | Comments: {result['comments']}")
        print(f"  Total chars: {result['total_chars']:,}")
        print(f"  Tokens: {result['tokens_in']:,} in / {result['tokens_out']:,} out")


def cmd_preview(args):
    """Quick entity extraction from seed."""
    from .config import Config
    from . import agents

    if not args:
        print("Usage: axl-swarm preview <seed.md>")
        return

    config = Config.from_seed(args[0])
    print(f"\n  Previewing: {os.path.basename(args[0])}")
    print(f"  Domain: {config.seed_domain}")
    print(f"  Question: {config.seed_question[:100]}\n")

    entities = agents.preview(config.seed_text, config)
    for e in entities:
        print(f"  → {e.get('name', '?')} ({e.get('type', '?')})")
        print(f"    {e.get('relevance', '')}\n")

    print(f"  Estimated cost for full run: ~${config.agent_count * 0.005 + config.rounds * config.agent_count * 0.02:.2f}")


def cmd_agents(args):
    """Generate and display agent profiles."""
    from .config import Config
    from . import agents

    if not args:
        print("Usage: axl-swarm agents <seed.md> [--agents N]")
        return

    overrides = parse_flags(args[1:])
    config = Config.from_seed(args[0], **overrides)

    print(f"\n  Generating {config.agent_count} agents from: {os.path.basename(args[0])}\n")
    profiles = agents.generate(config.seed_text, config.agent_count, config)

    for p in profiles:
        print(f"  ┌─ {p.get('id', '?')}: {p['name']}")
        print(f"  │  Role: {p['role']}")
        print(f"  │  {p.get('persona', '')[:200]}")
        print(f"  └{'─'*50}\n")

    print(f"  {len(profiles)} agents ready. Run with: axl-swarm run {args[0]}")


def cmd_signal(args):
    """Generate prediction signal from completed experiment."""
    from .config import Config
    from .state import State
    from . import signal

    if not args:
        print("Usage: axl-swarm signal <experiment_dir>")
        return

    exp_dir = args[0]
    db_path = os.path.join(exp_dir, "swarm.db")
    if not os.path.exists(db_path):
        print(f"  No database found at {db_path}")
        return

    state = State(db_path)
    config = Config()
    config.seed_question = state.get_meta("seed_question", "")

    # Detect which side has data
    for side in ["axl", "english"]:
        stats = state.get_stats(side)
        if stats["posts"] > 0:
            print(f"\n  Generating signal from {side} side ({stats['posts']} posts, {stats['comments']} comments)...\n")
            result = signal.generate(state, config, side)
            print(result)
            return

    print("  No data found in experiment.")


def cmd_monitor(args):
    """Launch the monitor dashboard."""
    from .server import start_server
    port = 9000
    for i, a in enumerate(args):
        if a == "--port" and i + 1 < len(args):
            port = int(args[i + 1])
    start_server(port)


def cmd_export(args):
    """Export experiment data to JSON."""
    from .state import State

    if not args:
        print("Usage: axl-swarm export <experiment_dir>")
        return

    db_path = os.path.join(args[0], "swarm.db")
    if not os.path.exists(db_path):
        print(f"  No database found at {db_path}")
        return

    state = State(db_path)
    data = state.export_all()
    out_path = os.path.join(args[0], "export.json")
    with open(out_path, "w") as f:
        json.dump(data, f, indent=2, default=str)
    print(f"  Exported to {out_path} ({os.path.getsize(out_path):,} bytes)")


def parse_flags(args):
    """Parse CLI flags into config overrides."""
    overrides = {}
    i = 0
    while i < len(args):
        if args[i] == "--mode" and i + 1 < len(args):
            overrides["mode"] = args[i + 1]; i += 2
        elif args[i] == "--compare":
            overrides["compare"] = True; i += 1
        elif args[i] == "--agents" and i + 1 < len(args):
            overrides["agent_count"] = int(args[i + 1]); i += 2
        elif args[i] == "--rounds" and i + 1 < len(args):
            overrides["rounds"] = int(args[i + 1]); i += 2
        elif args[i] == "--model" and i + 1 < len(args):
            overrides["model"] = args[i + 1]; i += 2
        elif args[i] == "--api-key" and i + 1 < len(args):
            overrides["api_key"] = args[i + 1]; i += 2
        elif args[i] == "--api-base" and i + 1 < len(args):
            overrides["api_base"] = args[i + 1]; i += 2
        elif args[i] == "--monitor":
            overrides["monitor"] = True; i += 1
        elif args[i] == "--port" and i + 1 < len(args):
            overrides["monitor_port"] = int(args[i + 1]); i += 2
        elif args[i] == "--sophon" and i + 1 < len(args):
            overrides["sophon_url"] = args[i + 1]; overrides["emit_events"] = True; i += 2
        else:
            i += 1
    return overrides


def print_help():
    print("""
axl-swarm — Multi-agent deliberation engine using AXL Protocol

COMMANDS:
  run <seed.md>              Run a deliberation
  preview <seed.md>          Extract entities (cheap, 1 LLM call)
  agents <seed.md>           Generate + review agent profiles
  signal <experiment_dir>    Generate prediction from completed run
  monitor                    Launch dashboard at localhost:9000
  export <experiment_dir>    Export data to JSON

RUN FLAGS:
  --mode axl|english|compare   Communication mode (default: english)
  --compare                    Shortcut for --mode compare
  --agents N                   Number of agents (default: 10)
  --rounds N                   Number of rounds (default: 12)
  --model MODEL                LLM model via litellm (default: anthropic/claude-sonnet-4-20250514)
  --api-key KEY                API key (or set ANTHROPIC_API_KEY / OPENAI_API_KEY env var)
  --api-base URL               Custom API base URL (for local models via litellm proxy)
  --monitor                    Open dashboard alongside execution
  --sophon URL                 Stream events to Sophon receiver

EXAMPLES:
  axl-swarm run seeds/medical-dx.md --compare
  axl-swarm run seeds/btc.md --mode axl --model ollama/llama3.1:70b
  axl-swarm preview seeds/health.md
  axl-swarm agents seeds/medical-dx.md --agents 15

AXL Protocol · https://axlprotocol.org
""")


if __name__ == "__main__":
    main()
