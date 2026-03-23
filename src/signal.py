"""Post-simulation signal generation — Sophon prediction output."""
from . import brain


SIGNAL_PROMPT = """You are the Sophon Intelligence Engine analyzing a completed multi-agent deliberation.

You have access to all posts and comments from the simulation. Analyze them and produce a structured prediction signal.

If agents spoke in AXL packets, decode them:
- π: = agent identity
- OBS = observation, INF = inference, CON = contradiction, MRG = merge/synthesis
- SEK = information request, YLD = belief change, PRD = prediction
- Number after operation (e.g. INF.78) = confidence 0-99
- $ = financial, @ = entity, # = metric, ! = event, ~ = state, ^ = value

Produce this EXACT output format:

═══ SOPHON PREDICTION SIGNAL ═══

QUESTION: [the original question from the seed]
ANSWER: [the consensus answer]
CONFIDENCE: [0-100]%
TIMEFRAME: [from context]

CONSENSUS FORMATION:
- Early rounds: [what happened]
- Middle rounds: [how debate developed]  
- Final rounds: [convergence or disagreement]

TOP 3 SUPPORTING ARGUMENTS:
1. [strongest argument with source agent]
2. [second strongest]
3. [third strongest]

TOP 3 COUNTER-ARGUMENTS:
1. [strongest counter with source agent]
2. [second counter]
3. [third counter]

BELIEF CHANGES:
[List any agents that changed their position during the debate, what they changed from/to, and why]

CONTRARIAN SIGNAL:
[What the minority position believes and why it might be right]

FINAL CALL: [One sentence. The prediction with conviction level.]
═══════════════════════════════════════"""


def generate(state, config, side="english"):
    """Generate prediction signal from completed experiment data."""
    # Gather all posts and comments
    posts = state.conn.execute(
        "SELECT p.*, a.name as agent_name, a.role as agent_role FROM posts p JOIN agents a ON p.agent_id = a.id WHERE p.side = ? ORDER BY p.created_at",
        (side,)
    ).fetchall()

    comments = state.conn.execute(
        "SELECT c.*, a.name as agent_name, a.role as agent_role FROM comments c JOIN agents a ON c.agent_id = a.id WHERE c.side = ? ORDER BY c.created_at",
        (side,)
    ).fetchall()

    # Build conversation summary
    conversation = []
    for p in posts:
        conversation.append(f"[POST by {p['agent_name']} ({p['agent_role']})] {p['content'][:500]}")

    for c in comments:
        conversation.append(f"[COMMENT by {c['agent_name']} on post #{c['post_id']}] {c['content'][:300]}")

    question = config.seed_question or "Analyze the deliberation and produce a prediction."
    user_msg = f"Original question: {question}\n\nFull deliberation ({len(posts)} posts, {len(comments)} comments):\n\n" + "\n\n".join(conversation)

    return brain.call_text(SIGNAL_PROMPT, user_msg, config)
