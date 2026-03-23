"""
axl-swarm core engine.
Replaces OASIS + CAMEL + MiroFish with a simple serial loop.

The loop:
  1. Load seed → 2. Generate agents → 3. For each round → 4. For each agent →
  5. Build prompt (persona + feed) → 6. Call LLM with tools → 7. Execute tool →
  8. Save to SQLite → 9. Clear (no history) → 10. Next → 11. Signal
"""
import os
import json
import time
from datetime import datetime
from .config import Config
from .state import State
from .rosetta import build_system_prompt
from . import agents as agent_gen
from . import brain
from . import tools
from . import signal


def run(config: Config, side: str = "english") -> dict:
    """Run a single deliberation (english or axl). Returns stats dict."""
    # Setup
    exp_id = f"exp_{int(time.time())}"
    exp_dir = os.path.join(config.experiment_dir, f"{exp_id}_{side}")
    os.makedirs(exp_dir, exist_ok=True)
    db_path = os.path.join(exp_dir, config.db_name)
    state = State(db_path)

    # Save metadata
    state.set_meta("experiment_id", exp_id)
    state.set_meta("side", side)
    state.set_meta("seed_path", config.seed_path)
    state.set_meta("seed_question", config.seed_question)
    state.set_meta("model", config.model)
    state.set_meta("rounds", config.rounds)
    state.set_meta("started_at", datetime.utcnow().isoformat())

    print(f"\n{'═'*60}")
    print(f"  AXL SWARM — {side.upper()} MODE")
    print(f"  Seed: {os.path.basename(config.seed_path)}")
    print(f"  Model: {config.model}")
    print(f"  Agents: {config.agent_count} | Rounds: {config.rounds}")
    print(f"{'═'*60}\n")

    # ═══ PHASE 1: GENERATE AGENTS ═══
    print("  [1/4] Generating agents...", end=" ", flush=True)
    t0 = time.time()
    profiles = agent_gen.generate(config.seed_text, config.agent_count, config)
    print(f"done ({time.time()-t0:.1f}s, {len(profiles)} agents)")

    for p in profiles:
        agent_id = p.get("id", f"agent-{profiles.index(p):02d}")
        state.add_agent(agent_id, p["name"], p["role"], p.get("persona", ""), side)
        print(f"    → {agent_id}: {p['name']} ({p['role']})")

    agent_list = state.get_agents(side)

    # ═══ PHASE 2: INITIAL POSTS ═══
    print(f"\n  [2/4] Seed posts...", end=" ", flush=True)
    t0 = time.time()
    for agent in agent_list[:min(3, len(agent_list))]:
        sys_prompt = build_system_prompt(agent["name"], agent["role"], agent["persona"], side, config.rosetta_path)
        user_msg = f"You are starting a new deliberation. The topic:\n\n{config.seed_text[:2000]}\n\nCreate your opening post with your expert perspective on this topic."

        result = brain.call(sys_prompt, user_msg, tools.TOOLS, config)
        if result.get("tool") in ("create_post", "create_comment"):
            tools.execute(result["tool"], result["arguments"], agent["id"], 0, state, side, config.truncate_after_newline)
    print(f"done ({time.time()-t0:.1f}s)")

    # ═══ PHASE 3: SIMULATION ROUNDS ═══
    print(f"\n  [3/4] Running {config.rounds} rounds...")
    total_input = 0
    total_output = 0
    total_errors = 0

    for round_num in range(1, config.rounds + 1):
        round_start = datetime.utcnow().isoformat()
        round_t0 = time.time()
        round_posts = 0
        round_comments = 0

        for agent in agent_list:
            # Build the feed context — what this agent sees
            feed = state.get_feed(round_num, side, limit=15)
            feed_text = _format_feed(feed, agent["id"])

            if not feed_text.strip():
                feed_text = f"No posts yet. The topic is:\n{config.seed_question or config.seed_text[:500]}"

            sys_prompt = build_system_prompt(agent["name"], agent["role"], agent["persona"], side, config.rosetta_path)
            user_msg = f"Round {round_num}/{config.rounds}. Here is the current deliberation feed:\n\n{feed_text}\n\nChoose ONE action: create_post, create_comment (with post_id), like_post, or pass_turn."

            result = brain.call(sys_prompt, user_msg, tools.TOOLS, config)

            if result.get("error"):
                total_errors += 1
                continue

            # Track token usage
            usage = result.get("usage", {})
            total_input += usage.get("input", 0)
            total_output += usage.get("output", 0)

            # Execute the tool
            tool_name = result.get("tool", "pass_turn")
            _, action_info = tools.execute(tool_name, result.get("arguments", {}), agent["id"], round_num, state, side, config.truncate_after_newline)

            if action_info.get("type") == "post":
                round_posts += 1
            elif action_info.get("type") == "comment":
                round_comments += 1

        # Log round
        state.log_round(round_num, side, round_start)
        elapsed = time.time() - round_t0
        stats = state.get_stats(side)
        print(f"    R{round_num:02d}/{config.rounds} | {elapsed:5.1f}s | posts:{stats['posts']:3d} comments:{stats['comments']:3d} | chars:{stats['total_chars']:,} | errors:{total_errors}")

    # ═══ PHASE 4: GENERATE SIGNAL ═══
    print(f"\n  [4/4] Generating prediction signal...", end=" ", flush=True)
    t0 = time.time()
    prediction = signal.generate(state, config, side)
    print(f"done ({time.time()-t0:.1f}s)")

    # Save signal
    signal_path = os.path.join(exp_dir, "signal.txt")
    with open(signal_path, "w") as f:
        f.write(prediction)

    # Save export
    export_path = os.path.join(exp_dir, "full_data.json")
    with open(export_path, "w") as f:
        json.dump(state.export_all(), f, indent=2, default=str)

    # Final stats
    final_stats = state.get_stats(side)
    final_stats["tokens_in"] = total_input
    final_stats["tokens_out"] = total_output
    final_stats["errors"] = total_errors
    final_stats["experiment_dir"] = exp_dir
    final_stats["signal"] = prediction

    state.set_meta("completed_at", datetime.utcnow().isoformat())
    state.set_meta("final_stats", final_stats)

    return final_stats


def compare(config: Config) -> dict:
    """Run both English and AXL side-by-side, produce comparison report."""
    print("\n" + "═"*60)
    print("  AXL SWARM — COMPARE MODE")
    print("═"*60)

    # Run English
    config_eng = Config.from_seed(config.seed_path, mode="english", model=config.model,
                                   agent_count=config.agent_count, rounds=config.rounds,
                                   api_key=config.api_key, api_base=config.api_base)
    eng = run(config_eng, side="english")

    # Run AXL
    config_axl = Config.from_seed(config.seed_path, mode="axl", model=config.model,
                                   agent_count=config.agent_count, rounds=config.rounds,
                                   api_key=config.api_key, api_base=config.api_base,
                                   rosetta_path=config.rosetta_path)
    axl = run(config_axl, side="axl")

    # Comparison report
    compression = eng["total_chars"] / max(axl["total_chars"], 1)
    report = _format_comparison(eng, axl, compression, config)
    print(report)

    # Save report
    report_path = os.path.join(config.experiment_dir, "comparison_report.txt")
    with open(report_path, "w") as f:
        f.write(report)

    return {"english": eng, "axl": axl, "compression": compression, "report": report}


def _format_feed(feed, current_agent_id):
    """Format the feed as context for an agent prompt."""
    lines = []
    for item in feed:
        post = item["post"]
        author = post.get("agent_name", "Unknown")
        lines.append(f"[Post #{post['id']} by {author} ({post.get('agent_role','')})]\n{post['content'][:600]}")
        for comment in item.get("comments", [])[:5]:
            c_author = comment.get("agent_name", "Unknown")
            lines.append(f"  └─ [Comment by {c_author}] {comment['content'][:300]}")
    return "\n\n".join(lines) if lines else ""


def _format_comparison(eng, axl, compression, config):
    """Format the terminal comparison report."""
    return f"""
{'═'*60}
  AXL SWARM — COMPARISON REPORT
{'═'*60}

  Seed: {os.path.basename(config.seed_path)}
  Question: {config.seed_question[:80]}
  Model: {config.model}
  Agents: {config.agent_count} | Rounds: {config.rounds}

{'─'*60}
                      ENGLISH         AXL
  Posts:              {eng['posts']:<16}{axl['posts']}
  Comments:           {eng['comments']:<16}{axl['comments']}
  Avg message:        {eng['avg_msg_len']:,} chars{' '*(10-len(str(eng['avg_msg_len'])))}{axl['avg_msg_len']:,} chars
  Total chars:        {eng['total_chars']:,}{' '*(16-len(f"{eng['total_chars']:,}"))}{axl['total_chars']:,}
  Compression:        —               {compression:.2f}x
{'─'*60}
  Tokens in:          {eng['tokens_in']:,}{' '*(16-len(f"{eng['tokens_in']:,}"))}{axl['tokens_in']:,}
  Tokens out:         {eng['tokens_out']:,}{' '*(16-len(f"{eng['tokens_out']:,}"))}{axl['tokens_out']:,}
  Errors:             {eng['errors']:<16}{axl['errors']}
{'─'*60}
  Cost (est):         ${(eng['tokens_in']*3 + eng['tokens_out']*15)/1_000_000:.2f}{' '*12}${(axl['tokens_in']*3 + axl['tokens_out']*15)/1_000_000:.2f}
  Total:              ${((eng['tokens_in']+axl['tokens_in'])*3 + (eng['tokens_out']+axl['tokens_out'])*15)/1_000_000:.2f}
{'═'*60}
"""
