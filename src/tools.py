"""Tool definitions and execution for axl-swarm agents."""
import re

TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "create_post",
            "description": "Create a new post in the deliberation feed. AXL mode: content MUST be a single-line AXL packet starting with π:",
            "parameters": {
                "type": "object",
                "properties": {
                    "content": {"type": "string", "description": "Post content. AXL: single-line π: packet. English: free text."}
                },
                "required": ["content"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "create_comment",
            "description": "Reply to an existing post. AXL mode: content MUST be a single-line π: packet with RE: referencing the post author.",
            "parameters": {
                "type": "object",
                "properties": {
                    "post_id": {"type": "integer", "description": "ID of post to reply to"},
                    "content": {"type": "string", "description": "Comment content. AXL: single-line π: packet. English: free text."}
                },
                "required": ["post_id", "content"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "like_post",
            "description": "Express agreement with a post without adding new information.",
            "parameters": {
                "type": "object",
                "properties": {
                    "post_id": {"type": "integer", "description": "ID of post to like"}
                },
                "required": ["post_id"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "pass_turn",
            "description": "Skip this turn. Only use when you have nothing meaningful to contribute.",
            "parameters": {"type": "object", "properties": {}, "required": []}
        }
    }
]


def execute(tool_name, arguments, agent_id, round_num, state, side="english", truncate=True):
    """Execute a tool call and save to state. Returns result message."""
    content = arguments.get("content", "")

    # AXL truncation: strip English explanation after the packet line
    if side == "axl" and truncate and content and "\n" in content:
        content = content.split("\n")[0]

    if tool_name == "create_post":
        post_id = state.add_post(agent_id, content, round_num, side)
        _maybe_update_belief(agent_id, round_num, content, side, state)
        return f"Post {post_id} created.", {"type": "post", "id": post_id, "content": content}

    elif tool_name == "create_comment":
        post_id = arguments.get("post_id", 1)
        comment_id = state.add_comment(agent_id, post_id, content, round_num, side)
        _maybe_update_belief(agent_id, round_num, content, side, state)
        return f"Comment {comment_id} on post {post_id}.", {"type": "comment", "id": comment_id, "post_id": post_id, "content": content}

    elif tool_name == "like_post":
        post_id = arguments.get("post_id", 1)
        state.add_like(agent_id, post_id, round_num, 1, side)
        return f"Liked post {post_id}.", {"type": "like", "post_id": post_id}

    elif tool_name == "pass_turn":
        return "Passed.", {"type": "pass"}

    return "Unknown tool.", {"type": "error"}


def _maybe_update_belief(agent_id, round_num, content, side, state):
    """Parse AXL packet and update belief state if applicable."""
    if side != "axl" or not content.startswith("π:"):
        return

    # Extract operation and confidence: |INF.78| or |CON.65|
    op_match = re.search(r"\|(OBS|INF|CON|MRG|SEK|YLD|PRD)\.(\d+)\|", content)
    if not op_match:
        return

    operation = op_match.group(1)
    confidence = int(op_match.group(2))

    # Extract direction indicators
    direction = "neutral"
    if "↑" in content or "BULL" in content.upper():
        direction = "positive"
    elif "↓" in content or "BEAR" in content.upper():
        direction = "negative"
    elif "→" in content:
        direction = "neutral"

    # Extract subject (first tagged value after operation)
    subject_match = re.search(r"\|[$@#!~^]([^|]+)", content[op_match.end():])
    subject = subject_match.group(0).strip("|") if subject_match else ""

    state.update_belief(agent_id, round_num, operation, confidence, direction, subject, content, side)
