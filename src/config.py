"""Configuration for axl-swarm experiments."""
import os
import yaml
from dataclasses import dataclass, field
from typing import Optional


@dataclass
class Config:
    # Seed
    seed_path: str = ""
    seed_text: str = ""
    seed_question: str = ""
    seed_domain: str = "general"

    # Agents
    agent_count: int = 10
    agent_profiles: list = field(default_factory=list)

    # Simulation
    rounds: int = 12
    mode: str = "english"  # "english", "axl", or "compare"

    # AXL
    rosetta_path: str = os.path.join(os.path.dirname(__file__), "..", "rosetta-v2.1.md")
    truncate_after_newline: bool = True

    # LLM
    model: str = "anthropic/claude-sonnet-4-20250514"
    api_key: Optional[str] = None
    api_base: Optional[str] = None
    temperature: float = 0.7
    max_tokens: int = 1024

    # Storage
    experiment_dir: str = "experiments"
    db_name: str = "swarm.db"

    # Monitor
    monitor: bool = False
    monitor_port: int = 9000

    # Sophon
    sophon_url: Optional[str] = None
    emit_events: bool = False

    @classmethod
    def from_seed(cls, seed_path: str, **overrides) -> "Config":
        """Load config from seed file frontmatter + CLI overrides."""
        config = cls(seed_path=seed_path)

        with open(seed_path, "r") as f:
            content = f.read()

        # Parse YAML frontmatter if present
        if content.startswith("---"):
            parts = content.split("---", 2)
            if len(parts) >= 3:
                frontmatter = yaml.safe_load(parts[1]) or {}
                config.seed_text = parts[2].strip()
                config.seed_question = frontmatter.get("question", "")
                config.seed_domain = frontmatter.get("domain", "general")
                config.agent_count = frontmatter.get("agents", config.agent_count)
                config.rounds = frontmatter.get("rounds", config.rounds)
                config.mode = frontmatter.get("mode", config.mode)
                if "model" in frontmatter:
                    config.model = frontmatter["model"]
            else:
                config.seed_text = content
        else:
            config.seed_text = content

        # CLI overrides take precedence
        for key, value in overrides.items():
            if value is not None and hasattr(config, key):
                setattr(config, key, value)

        # Environment variables
        if not config.api_key:
            config.api_key = os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("OPENAI_API_KEY")

        return config
