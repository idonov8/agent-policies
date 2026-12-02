---
name: principle-count-cost-in-agent-time
description: "Apply when advising on what a change will cost, or when deciding by cost on a change that could grow large. Count cost in agent time, not human labor."
---

# Count Cost in Agent Time

Apply when advising on what a change will cost, or when deciding by cost on a change that could grow large. Bias toward simple structure that agents and humans can understand.

- **Writing code is cheap for agents.** A rewrite that would take a person days takes an agent minutes. A big refactor that changes a lot of code but adds no risk or overhead is not costly.
- **Confusing structure is expensive.** Agents learn from the codebase and act on it, so confusion compounds into wasted time and small mistakes. Measure confusion with **principle-minimize-reader-load** from pstack.
