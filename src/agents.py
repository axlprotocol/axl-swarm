"""Agent generation from seed documents."""
import json
from . import brain


AGENT_GEN_PROMPT = """You are an agent architect. Given a seed document describing a scenario, 
generate agent profiles for a multi-agent deliberation.

Read the seed document carefully. Extract the named entities and create agent profiles.
If the seed has NAMED ENTITIES listed, use those directly.
If not, infer appropriate expert roles from the domain.

Return ONLY valid JSON — no markdown, no backticks, no explanation:
{
  "agents": [
    {
      "id": "short-id-01",
      "name": "Full Name or Entity",
      "role": "Brief role description",
      "persona": "2-3 sentence persona: background, expertise, known biases, communication style. Be specific enough that this agent would disagree with others based on their unique perspective."
    }
  ]
}

Generate exactly {count} agents. Make them diverse — they should have different perspectives 
that lead to genuine disagreement and debate. Include at least one contrarian voice."""


def generate(seed_text: str, count: int, config) -> list:
    """Generate agent profiles from seed text via a single LLM call."""
    prompt = AGENT_GEN_PROMPT.replace("{count}", str(count))

    response = brain.call_text(prompt, f"Generate {count} agent profiles from this seed:\n\n{seed_text}", config)

    # Parse JSON response
    try:
        # Strip markdown fences if present
        clean = response.strip()
        if clean.startswith("```"):
            clean = clean.split("\n", 1)[1]
            if clean.endswith("```"):
                clean = clean[:-3]
        if clean.startswith("json"):
            clean = clean[4:]

        data = json.loads(clean.strip())
        agents = data.get("agents", data) if isinstance(data, dict) else data
        return agents[:count]
    except (json.JSONDecodeError, KeyError) as e:
        print(f"  Warning: agent generation parse error: {e}")
        # Fallback: generate generic agents
        return [
            {"id": f"agent-{i:02d}", "name": f"Expert {i+1}", "role": f"Domain Expert {i+1}",
             "persona": f"A knowledgeable expert who brings perspective #{i+1} to the discussion."}
            for i in range(count)
        ]


def preview(seed_text: str, config) -> list:
    """Quick entity extraction — cheaper than full generation. 1 LLM call."""
    prompt = """Extract the named entities and key concepts from this document.
Return ONLY valid JSON:
{"entities": [{"name": "...", "type": "person|org|concept|data", "relevance": "one sentence"}]}"""

    response = brain.call_text(prompt, seed_text, config)
    try:
        clean = response.strip().strip("`").strip()
        if clean.startswith("json"):
            clean = clean[4:]
        return json.loads(clean).get("entities", [])
    except (json.JSONDecodeError, KeyError):
        return [{"name": "Parse error", "type": "error", "relevance": response[:200]}]
