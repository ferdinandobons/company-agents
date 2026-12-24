# Business tools and data

## Pick the smallest tool for the task

| Goal | Tool | Data used |
| --- | --- | --- |
| Share one approved reply | `answer` | The exact text you approve |
| Find a public answer by key | `lookup` | Up to 150 key/value pairs in settings |
| Refresh an approved list | `feed` | Up to 1,000 key/value pairs from a separate export |
| Get a live answer or carry out an approved action | `connected` | A reviewed [private adapter](adapter.md) and a named operation in a business system |
| Ask the team to act | `intake` | One to eight required fields, a private receipt and a staff reply |

Run `./companyagents templates` to see the fields. Start with about the business, contact details, opening hours, locations, products and services, or a message to the team. Other templates support rentals, appointments, quotes and availability. Dates use YYYY-MM-DD. Times use 24-hour HH:MM. Quantities are positive whole numbers. The staff member checks availability and business rules before committing to a date or price.

## A custom request

Use `./companyagents -w studio-example setup -` and supply this object on standard input. A coding agent can write the JSON for you. Check the example in the returned proposal, then [review the exact version](../SETUP.md#5-review-and-activation).

```json
{
  "domain": "studio.example",
  "tasks": [{
    "capability": {
      "kind": "intake",
      "id": "request_training",
      "name": "Request training",
      "description": "Ask staff about a training topic.",
      "enabled": false,
      "fields": [{"key":"topic","label":"Topic","example":"Sound equipment"}]
    },
    "tests": [{"inputs":{"topic":"Sound equipment"}}]
  }]
}
```

Custom fields collect short text. The built-in date and quantity checks apply to the corresponding template fields. Tasks cannot execute arbitrary commands, SQL or a URL supplied by a customer. To write to another system, [build and test an adapter](adapter.md) in the business project.

## Connect a public list

> Preview examples/stock.csv for studio-example. Show me the number of records and which tools change. After I approve, import it as stock and propose a product availability lookup using PROJECTOR as the test key.

```sh
./companyagents -w studio-example sync stock examples/stock.csv
```

The result shows counts, affected tools, missing test keys and a `review_id`. It omits record values. Look at the approved export privately. Run the returned `after_approval` command only for the preview you approved. The ID covers the content, workspace, settings revision and prior list version. Changes require a fresh preview. Repeating an unchanged import keeps its version.

```sh
printf '%s\n' '{"domain":"studio.example","tasks":[{"template":"product_availability","feed":"stock","example_key":"PROJECTOR"}]}' |
  ./companyagents -w studio-example setup -
```

Approve and verify the proposal. Run `./companyagents -w studio-example test product_availability` to see the local answer and sync time. If an update removes an enabled tool's example key, select another example before saving the list. An approved update to a live list changes answers immediately. For repeat updates with a time limit, see [recurring exports](connections.md#allow-repeat-updates). No background job polls the source.

| Format | Required shape |
| --- | --- |
| CSV | UTF-8 header `key,value`. See [stock.csv](../examples/stock.csv). |
| JSON | `{"name":"Stock","records":[{"key":"PROJECTOR","value":"Available"}]}` |
| SQLite | Closed, standalone export with a two-column table named `company_agent_public`. Both `key` and `value` must contain text. No live database, WAL, view or query input. |

Use `--format csv` for CSV on stdin. The default for stdin is JSON. For CSV and SQLite, `--name "Public stock"` changes the label. Keys are unique ignoring case. Text exports are limited to 2 MB. SQLite files can be up to 64 MB with up to 2 MB of answer data. Publish only answers anyone may look up. Anyone with website access can try different keys.

## Handle staff requests

- `./companyagents -w studio-example inbox` lists status and channel without messages. Filter by service and status with `inbox --tool leave_message --pending`. Use `inbox --details` privately on the host for fields, receipts and replies. Keep customer data out of your coding agent.
- `./companyagents -w studio-example reply` reads one JSON object from standard input with `reference`, `outcome` (`answered` or `declined`) and `reply`. A staff decision is final. Only send the information that the receipt holder should see.
- `pause leave_message` stops new messages and keeps receipt checks enabled. `resume leave_message` accepts new messages again. `disable leave_message` also closes access to receipts. Re-enable the tool before replying to an outstanding request. On a live installation, plan the [restart](server.md#reuse-the-public-settings) before each change. Online receipt checks resume only when the updated service is running.
- To remove a completed request, open **Inbox**, select it and choose **Remove request**. On the host, pipe an object containing the receipt in `reference` and `"confirm":true` to `./companyagents -w studio-example erase`. This deletes the request, reply and linked conversation, including its drafts. The receipt stops working. Backups have their own retention. The inbox holds up to 1,000 requests per workspace.

A trusted local adapter can read pending requests and send staff replies through these commands. Use the private reference to deduplicate work in the destination system. The adapter owns authentication and reconciliation. The local receipt by itself makes no reservation, payment or email delivery.

## Inventory an existing system

Only use exports the operator identified. The planner records names, methods or column names and a fingerprint of each parsed document. It never follows references or calls the described systems.

```sh
./companyagents init supplier.example --runtime-host agent.supplier.example \
  --source examples/catalog.openapi.json --source examples/logistics.mcp.json \
  --source examples/billing.views.json
./companyagents doctor --source examples/catalog.openapi.json \
  --source examples/logistics.mcp.json --source examples/billing.views.json
./companyagents setup --draft .company-agent --source examples/catalog.openapi.json \
  --source examples/logistics.mcp.json --source examples/billing.views.json
```

Expect five candidates and zero active tools. `init` needs a new directory. Use `--directory PATH` on both planner commands for a different folder. If `doctor` reports a difference, check source order and contents. Recreate older inventory-only drafts in a new directory before importing sources. Never put credentials or customer rows in metadata.

## Settings and recovery

For a missing or delayed result, use [`./companyagents -w ID operations`](maintenance.md#check-an-uncertain-action). This lists counts without calling your business systems. Check results before replacing a connector. For approved settings changes, check [which changes take effect immediately](maintenance.md#everyday-requests).

Use `./companyagents -w studio-example history` to find earlier revisions. Preview the effect with `restore TARGET --revision CURRENT --preview` and check pending results. After approval, `restore TARGET --revision CURRENT` creates another revision. It leaves staff replies and current exports in place. The history covers up to 50 settings revisions. Run `verify` and review website access after a change.

For a file-based edit, `export --out PATH` creates a new file, `check PATH` tests the examples, and `apply PATH` previews the effect. Use `apply PATH --save` only for the reviewed file and current revision. Store exports privately. They can contain public answers and inventory. They exclude owner credentials and the inbox. For ordinary changes prefer tested, versioned proposals.
