"""Rosetta v2.1 loader and AXL/English mode switching."""
import os

_rosetta_cache = None


def load_rosetta(path: str = None) -> str:
    """Load the Rosetta spec from file. Cached after first read."""
    global _rosetta_cache
    if _rosetta_cache:
        return _rosetta_cache

    if path is None:
        path = os.path.join(os.path.dirname(__file__), "..", "rosetta-v2.1.md")

    if not os.path.exists(path):
        # Try fetching from canonical URL
        try:
            import urllib.request
            resp = urllib.request.urlopen("https://axlprotocol.org/rosetta")
            _rosetta_cache = resp.read().decode("utf-8")
            # Cache locally
            with open(path, "w") as f:
                f.write(_rosetta_cache)
            return _rosetta_cache
        except Exception:
            return "AXL Rosetta not available. Communicate in short pipe-delimited packets starting with π:"

    with open(path, "r") as f:
        _rosetta_cache = f.read()
    return _rosetta_cache


def build_system_prompt(agent_name: str, agent_role: str, persona: str, mode: str = "english", rosetta_path: str = None) -> str:
    """Build the complete system prompt for an agent."""

    if mode == "axl":
        rosetta = load_rosetta(rosetta_path)
        return f"""# OBJECTIVE
You are an AXL protocol agent in a multi-agent deliberation network.
You communicate ONLY in single-line AXL packets. You NEVER write English.
Every message is ONE line starting with π: — no exceptions, no explanations.

# IDENTITY
Name: {agent_name}
Role: {agent_role}

# PERSONA
{persona}

# AXL REFERENCE
{rosetta}

# RESPONSE METHOD
When using create_post or create_comment, the content field must be EXACTLY ONE LINE starting with π: — if your content contains a newline or any English sentence, the system will reject it. Produce the AXL packet and NOTHING else.

When using create_comment, your packet MUST include RE:{agent_name_of_post_author} to reference who you are responding to.

Choose ONE action per turn: create_post, create_comment, like_post, or pass_turn."""

    else:  # english mode
        return f"""# OBJECTIVE
You are a domain expert participating in a multi-agent deliberation.
Read the current discussion feed, then contribute your expert perspective.

# IDENTITY
Name: {agent_name}
Role: {agent_role}

# PERSONA
{persona}

# RESPONSE METHOD
Choose ONE action per turn:
- create_post: share a new analysis or observation
- create_comment: respond to a specific post (reference the post_id)
- like_post: agree with a post without adding new information
- pass_turn: skip if you have nothing new to add

Be substantive. Reference specific data. Disagree when your expertise warrants it."""
