# Curated Data Guide

Curated data lives in `scenarios.py` (and `bcp.py` for BCP defaults). Each scenario
may carry a `curated` dict. `curated_for_scenario(title)` resolves and merges the
right defaults by category (BCP, IT, Business Operations).

## Schema

```python
{
  "domain_highlights": {
    "Domain Name Substring": ["Clean highlight sentence.", "..."]
  },
  "question_facts": [
    {
      "all": ["term that must appear"],
      "any": [["group", "of", "terms"], ["another group"]],
      "speech": ["regex pattern to extract a clean answer"]
    }
  ],
  "asr_fixes": [
    ["raw transcript pattern", "Replacement Text"]
  ],
  "domain_rules": [
    {
      "keys": ["domain name substring"],
      "terms": ["search term in transcript"],
      "actions": [
        {"title": "CAPA title", "owner": "Role", "due_days": 30}
      ]
    }
  ]
}
```

- `domain_highlights`: keys match domain names by substring (case-insensitive).
- `question_facts`: `all` terms must all appear in the question text; `any` needs one
  full group; `speech` regexes extract clean answer sentences from the transcript.
- `asr_fixes`: pairs applied to the transcript before analysis.
- `domain_rules`: drives derived CAPA items per domain.

## Authoring steps

1. Find the scenario title in `scenarios.py` (or `bcp.py`).
2. Add or edit its `curated` dict.
3. Write clean `domain_highlights` sentences for each capability domain.
4. Add `question_facts` with `all`/`any`/`speech`.
5. Add `asr_fixes` and `domain_rules` if needed (BCP inherits defaults).
6. Run `python tests/validate_curated.py` and `python tests/test_aar_quality.py`.
7. Run `python draft_curated.py <scenario.json>` to generate a starting draft.
"