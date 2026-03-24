#!/usr/bin/env python3
"""
axl-swarm: A lightweight multi-agent deliberation engine using AXL Protocol.
Replaces 25,000 lines of OASIS/CAMEL/MiroFish with ~400 lines of clean Python.

Usage:
    axl-swarm run seed.md                    # English mode
    axl-swarm run seed.md --mode axl         # AXL mode  
    axl-swarm run seed.md --compare          # Side-by-side comparison
    axl-swarm preview seed.md                # Show entities before spending tokens
    axl-swarm agents seed.md                 # Generate + review agent profiles
    axl-swarm signal experiments/exp_001/    # Generate prediction from completed run
    axl-swarm monitor                        # Launch dashboard at :9000

AXL Protocol · 2026 · https://axlprotocol.org
Apache 2.0 License
"""
