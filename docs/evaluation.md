# Check how customers' questions are understood

After enabling tools, run `./companyagents -w ID evaluate`. This quick offline check uses the exact tool names, checks missing fields and tries quantity corrections where possible. It makes no model calls. A pass here says little about everyday language.

## Test your own examples

Ask your coding agent to adapt [the example](../examples/evaluation.json) to your enabled tools. Use fictional questions. Include two similar services, a correction, a change of topic and a question your business cannot answer. Include each language you expect customers to use. Write the expected answers independently of the model.

```sh
./companyagents -w ID evaluate examples/evaluation.json
```

The example requires `opening_hours` and `request_rental` with their standard required fields. You can also pipe a JSON object to `evaluate -`.

- `tools` lists the enabled IDs that may compete for each question. Match the customer-facing selection. Use separate model tests for guests and protected services. Each protected model test must use the same access level, connector and adapter build.
- Each case starts a separate draft. The optional `language` label is only for reporting.
- Each turn has `text` and the expected `tool`, or `null` for no match. Supply all expected `inputs` after that turn as strings, including fields carried over. The default is an empty object.
- Use `missing` to check the remaining field names. For an ambiguous edit use `"clarify": true`, name the affected fields in `missing` and leave them out of `inputs`. Test both a direct clarification and a change to an unrelated field.

## Try a tool change offline

For the [equipment example](conversations.md#configure-the-business-adapter), this local check carries only the approved quantity into the quote. An invalid edit removes the old quantity. The next valid answer keeps the chosen branch.

```sh
./companyagents -w ID evaluate - <<'JSON'
{
  "tools": ["stock", "reserve"],
  "cases": [{
    "language": "en",
    "turns": [
      {"text": "stock", "tool": "stock"},
      {"text": "two", "tool": "stock", "inputs": {"units": "2"}},
      {"text": "reserve", "tool": "reserve", "inputs": {"quantity": "2"}, "missing": ["branch"]},
      {"text": "West", "tool": "reserve", "inputs": {"quantity": "2", "branch": "West"}},
      {"text": "quantity: 0", "tool": "reserve", "inputs": {"branch": "West"}, "clarify": true, "missing": ["quantity"]},
      {"text": "Just one", "tool": "reserve", "inputs": {"quantity": "1", "branch": "West"}}
    ]
  }]
}
JSON
```

This checks fields and routing. No stock, price or order is requested. In a separate model test try “How much for those?” instead of `reserve`. For “Start a new quote”, expect empty inputs.

## Test the model with permission

For a quick check, run `./companyagents -w ID readiness --check-model local` with a running model. To test DeepSeek, get approval first and use `--check-model deepseek --confirm-paid`. This sends one request with the name of a guest service and no field values. `no_match` means no valid selection reached the checker. `unexpected_inputs` means the model selected the service and suggested extra details. A passing check covers only this one question.

Include fictional examples in each language the business expects. Test [local names](adapter.md#names-customers-use), date ranges with an explicit year, an edit, an unrelated question and a request that leaves a detail out. Check that the missing detail is requested. Repeat important cases because a model can answer differently on another run.

Use an existing [model session](protocols.md#optional-model-sessions). Review every test question and the selected tool names and labels first. The model can receive the current question (up to 240 characters), the approved tool list and field labels, the current tool, missing field names and eligible destinations for a tool change. Earlier messages, saved input values and expected answers stay out of the prompt. Never include personal details, credentials or private references in test text. **DeepSeek receives test data and charges for usage.** Ask the owner before sending anything. Choose one command.

```sh
./companyagents -w ID evaluate examples/evaluation.json --provider local --limit 3
./companyagents -w ID evaluate examples/evaluation.json --provider deepseek --limit 3 --confirm-paid
```

The attempt limit is per run, from 1 to 100. The session's own allowance also applies. A supervised service can process up to four calls at once. This test runs turns in order. A failed attempt can still cost money. The model must select at least one tool to pass. Use a question that requires more than matching a tool name.

| Turn source | Meaning |
| --- | --- |
| `rules` | No model call was needed. |
| `model` | The model selected a tool or explicitly found no match. |
| `fallback` | The model missed the tool and a rule supplied it. This counts as a failure. |
| `rejected` | The model returned an invalid answer or suggested a field the router discarded. This also fails. |

The report gives case and turn numbers without printing questions or values. After a mismatch it skips the rest of that case. Review each mismatch and each tool without a passing example in `untested_tools`. Check `excluded_tools` for enabled services omitted from the test set. Exit code 0 means the checks passed, 1 means they fell short and 2 means the run could not complete.

Evaluation checks routing only. It stops before customer authentication, business calls, confirmations and staff submissions. It does not save conversations, resume saved requests or load customer preferences. Use the [conversation checks](conversations.md) and [adapter tests](adapter.md) to verify real outcomes separately.
