"""
seed.py — Parse seed markdown documents into structured experiment configs.

Seed format:
  ---
  question: The question agents will debate
  domain: Domain name
  agents: Number of agents (default 10)
  rounds: Number of rounds (default 12)
  mode: english | axl | compare
  model: LLM model name (default from config)
  ---
  [Body text with context, data, named entities, and options]
"""

import re
from dataclasses import dataclass, field
from typing import List, Optional
from pathlib import Path


@dataclass
class SeedEntity:
    """A named entity extracted from the seed."""
    index: int
    handle: str       # @Dr.Chen, @SAT-01, etc.
    name: str         # Full display name
    description: str  # Role description


@dataclass  
class SeedOption:
    """A debate option."""
    label: str        # A, B, C, D
    text: str         # Full option text


@dataclass
class Seed:
    """Parsed seed document."""
    # From frontmatter
    question: str
    domain: str = "general"
    agents: int = 10
    rounds: int = 12
    mode: str = "compare"  # english | axl | compare
    model: Optional[str] = None
    
    # From body
    body: str = ""
    entities: List[SeedEntity] = field(default_factory=list)
    options: List[SeedOption] = field(default_factory=list)
    
    # Metadata
    path: Optional[str] = None
    
    @property
    def filename(self) -> str:
        return Path(self.path).stem if self.path else "unknown"


def parse_seed(filepath: str) -> Seed:
    """Parse a seed markdown file into a Seed object."""
    text = Path(filepath).read_text()
    
    # Split frontmatter and body
    frontmatter = {}
    body = text
    
    fm_match = re.match(r'^---\s*\n(.*?)\n---\s*\n(.*)$', text, re.DOTALL)
    if fm_match:
        fm_text, body = fm_match.group(1), fm_match.group(2)
        for line in fm_text.strip().split('\n'):
            if ':' in line:
                key, val = line.split(':', 1)
                key = key.strip().lower()
                val = val.strip()
                # Type coerce
                if key in ('agents', 'rounds'):
                    try: val = int(val)
                    except: pass
                frontmatter[key] = val
    
    # Extract named entities: "N. @Handle — Description"
    entities = []
    entity_pattern = re.compile(
        r'^\d+\.\s+(@[\w._-]+)\s*[—–-]\s*(.+?)\.?\s*(?:$|\n)',
        re.MULTILINE
    )
    for i, match in enumerate(entity_pattern.finditer(body)):
        handle = match.group(1)
        desc = match.group(2).strip()
        # Extract name from handle: @Dr.Chen → Dr.Chen
        name = handle.lstrip('@').replace('_', ' ')
        entities.append(SeedEntity(
            index=i,
            handle=handle,
            name=name,
            description=desc,
        ))
    
    # Extract options: "Option A: ..."
    options = []
    option_pattern = re.compile(
        r'Option\s+([A-Z]):\s*(.+?)(?=Option\s+[A-Z]:|$)',
        re.DOTALL
    )
    for match in option_pattern.finditer(body):
        label = match.group(1)
        text_content = match.group(2).strip()
        # Clean up — take first line or first sentence
        text_content = text_content.split('\n')[0].strip()
        options.append(SeedOption(label=label, text=text_content))
    
    return Seed(
        question=frontmatter.get('question', ''),
        domain=frontmatter.get('domain', 'general'),
        agents=frontmatter.get('agents', 10),
        rounds=frontmatter.get('rounds', 12),
        mode=frontmatter.get('mode', 'compare'),
        model=frontmatter.get('model'),
        body=body.strip(),
        entities=entities,
        options=options,
        path=filepath,
    )


def list_seeds(seeds_dir: str = "seeds") -> List[str]:
    """List all .md files in the seeds directory."""
    p = Path(seeds_dir)
    if not p.exists():
        return []
    return sorted([str(f) for f in p.glob("*.md")])


if __name__ == "__main__":
    import sys
    if len(sys.argv) < 2:
        # List all seeds
        for f in list_seeds("/opt/axl-swarm/seeds"):
            seed = parse_seed(f)
            print(f"  {seed.filename:35s} {seed.domain:25s} {len(seed.entities)} entities  {len(seed.options)} options")
            print(f"    Q: {seed.question[:80]}")
    else:
        seed = parse_seed(sys.argv[1])
        print(f"Question: {seed.question}")
        print(f"Domain:   {seed.domain}")
        print(f"Agents:   {seed.agents}")
        print(f"Rounds:   {seed.rounds}")
        print(f"Mode:     {seed.mode}")
        print(f"Entities: {len(seed.entities)}")
        for e in seed.entities:
            print(f"  {e.handle:20s} {e.description[:60]}")
        print(f"Options:  {len(seed.options)}")
        for o in seed.options:
            print(f"  {o.label}: {o.text[:80]}")
