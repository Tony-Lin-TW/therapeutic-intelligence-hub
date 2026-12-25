# Using the data with language models

Three ways in, from simple to flexible.

## 1. Passages for retrieval

`knowledge.jsonl` holds one self-contained passage per line with `id`, `kind`, `title`, `body`, `sources`, `status`. Embed `title + body`, and show `sources` and `status` next to any answer.

## 2. SQL

`knowledge.db` is plain SQLite with full-text search:

```sql
SELECT d.name, s.population, s.first_choice
FROM scenarios s JOIN diseases d ON d.id = s.disease_id
JOIN drug_uses u ON u.disease_id = d.id
WHERE u.drug = 'trastuzumab deruxtecan' AND s.stage LIKE '%etastatic%';
```

## 3. Tools for an agent

`hub/tools.py` has seven functions with JSON Schema descriptions: `search_knowledge`, `list_diseases`, `get_disease`, `find_scenarios`, `get_drug`, `recent_updates`, `chart_data`.

```python
import json
import anthropic  # pip install anthropic
from hub import tools

client = anthropic.Anthropic()  # reads ANTHROPIC_API_KEY
SYSTEM = (
    "Answer only from tool results. Cite the source links you used. If a result has status 'draft', say it is not "
    "clinician-reviewed. If the tools return no match, say so instead of answering from memory. Never give doses."
)


def ask(question: str) -> str:
    messages = [{"role": "user", "content": question}]
    for _ in range(8):
        reply = client.messages.create(model="claude-sonnet-5-6", max_tokens=2000, system=SYSTEM, tools=tools.TOOL_SPECS, messages=messages)
        if reply.stop_reason != "tool_use":
            return "".join(b.text for b in reply.content if b.type == "text")
        messages.append({"role": "assistant", "content": reply.content})
        results = [{"type": "tool_result", "tool_use_id": b.id, "content": json.dumps(tools.call(b.name, b.input))} for b in reply.content if b.type == "tool_use"]
        messages.append({"role": "user", "content": results})
    return "Stopped after 8 steps."
```

For OpenAI-style APIs, wrap each spec: `{"type": "function", "function": {"name": s["name"], "description": s["description"], "parameters": s["input_schema"]}}`.

`chart_data` returns `{"points": [{"label", "value"}]}`, which goes straight into Altair, Plotly or a chart component.

## Before you put a chatbot in front of people

- Test it on questions with known answers, including ones the data cannot answer.
- Keep the review status visible. A fluent answer hides a draft.
- Do not feed it NCCN or ESC text. NCCN sells licensed AI and MCP access for that purpose.
- Tell users not to enter patient details.
