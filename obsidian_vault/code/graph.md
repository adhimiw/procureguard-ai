---
tags: [code, agent]
module: src/agent/graph.py
---
# graph

Lean LangGraph `StateGraph` orchestrating local `ChatOllama` tool-calling loops with bounded recursion (`cap = 6`), 2x retry, and a deterministic Verification Gate.

## Execution Flow
1. `agent` node invokes `ChatOllama` bound to the 6 tools from [[registry]].
2. Conditional edge routes tool calls to `ToolNode` and loops back until synthesis completes or hits recursion cap.
3. `verify_response_against_tools()` verifies cited filenames (`.pdf`, `.docx`, `.xlsx`) and `$USD` figures against actual tool outputs.

## Connected Modules
- Depends on: [[registry]]
- Used by: [[app]], [[run_benchmark]]
- Back to [[Home]]
