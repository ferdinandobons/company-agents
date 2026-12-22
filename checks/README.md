# Offline checks for a self-hosted, open source company agent

22 December 2026 · All examples use fictional data. The scripts run locally without a server, network traffic, AI models, customer accounts or live business systems. Rentals, prices in euros and fixed UTC times are test inputs. The proposal leaves the target industry and country open.

These experiments ask three questions. Do the proposed messages pass schema validation? What happens if a business system changes a record but fails to acknowledge it? When could a customer get the same range of choices without a company agent?

Run the commands below from this directory. The scripts print JSON to standard output. An empty diff means the output matches the recorded run. The two Python scripts require only the standard library. The recorded run used Python 3.14.7 and Node.js 22.23.3.

## 1. What the schema can check

The proposed product exposes **one public company agent**. [poppy.json](poppy.json) describes one conversation endpoint and a separate MCP interface. Internal teams may divide the work behind the same public identity. [two-entries.json](two-entries.json) is a **protocol control only**, outside the product design. It checks whether the schema accepts two conversation entries. This result says nothing about how a client would select an entry.

Both samples use the reserved domain `company.example`. The examples name account permissions but omit the OAuth metadata and enforcement required for real account access.

- [messages.json](messages.json) collects six separate message examples. The array groups samples for testing only. An HTTP client would have to construct the appropriate request bodies. The first four messages show a request, a proposal, an approval attributed to the user and a pending verification. The final two show a new conversation in which the same customer asks for the outcome. The example defines `case_id` and the fields inside `data` and `terms` for its own use.
- [tasks.json](tasks.json) illustrates a response from the `tasks.endpoint` in the single-agent example. [feedback.json](feedback.json) illustrates optional feedback about an unsupported request. The list of excluded tasks does not mention changing the return location. The report omits personal details and identifiers.

[validate.cjs](validate.cjs) uses Ajv with JSON Schema 2020-12 and format checks. It loads 12 schemas and validates examples against four of them directly. **All 22 checks matched expectations.** The validator accepted ten ordinary examples and rejected nine malformed variants. It also accepted three counterexamples. An approval can reference a different revision, the proposed terms can be empty, and a feedback description can contain an identifying reference. Applications must check those conditions separately. [See the complete schema results](schema-results.json).

The [upstream schemas](schemas/) are unchanged copies retrieved on 22 December 2026 from the [Personal Agent Protocol kit](https://github.com/personal-agent-protocol/personal-agent-protocol/tree/main/skills/implement-personal-agent-protocol/schemas). The [upstream license](schemas/LICENSE) and [Git blob identifiers](schema-git.json) accompany them. The script compares the files with those identifiers before loading them. The [Poppy 1.0 specification](https://personalagentprotocol.org/docs/1.0/spec) and [Operations v3 extension](https://personalagentprotocol.org/docs/1.0/extensions/operations) describe how implementations should interpret the fields.

Use Node.js 22 with Ajv 8.17.1 and ajv-formats 3.0.1. If both packages are already available, run the check directly. Otherwise this optional setup installs them in a temporary directory. Only the installation needs network access.

```sh
DEPS="$(mktemp -d)"
npm install --prefix "$DEPS" --ignore-scripts --no-audit --no-fund --save-exact ajv@8.17.1 ajv-formats@3.0.1
export NODE_PATH="$DEPS/node_modules"
```

```sh
node validate.cjs schemas | diff -u schema-results.json -
```

We did not run the [deployment validator](https://personalagentprotocol.org/kit/company). HTTPS discovery, session verification, sign-in, permissions, network exchanges and real clients such as Muse remain untested.

## 2. What happens after approval

[case.py](case.py) creates two temporary SQLite databases. One holds the local decision record. The other simulates a business system that accepts duplicate writes. Each scenario covers a single case, P-27. The program takes the permissions of clients A and B as inputs and performs no authentication. The simulated company requires user approval. The script checks the reported approver without verifying a real person's action.

```sh
python3 case.py | diff -u case-results.json -
```

The program raises an error if an outcome differs from the expectation. [All 21 observations](case-results.json) include the following results.

- Eight threads submitted the same operation 32 times against the same intact local ledger using one operation ID. The mock system recorded one change.
- A lost response after a write left the case in `verifying`. Reopening the ledger and retrying avoided a second write. Reading the recorded change confirmed success. A simulated interruption before the write left the outcome unresolved. A person or a stronger guarantee from the business system would be needed to proceed.
- A proposed increase from €18 to €23 required fresh approval. In another scenario the system recorded €20 after approval of €18. The check flagged the mismatch for human review after the write. To prevent a mismatch at write time, the business system could check and apply the approved terms in a single atomic operation.
- **The negative control produced a duplicate.** Restoring a backup taken before the request erased the local record of the first write. A retry then produced a second change. The program detected it too late. Keep writes paused after a restore or migration until the records agree. If the business system cannot deduplicate requests or verify the outcome reliably, route the case to an operator.

The simulated failure is intentional. It illustrates the limits of this local design. The experiment cannot establish the behavior of any real product, distributed concurrency guarantees, agent quality, authentication strength, protocol compliance or commercial value.

## 3. When a fixed list is enough

[offers.py](offers.py) enumerates all 15 nonempty subsets of four fictional offers for four lights on Saturday. The offers cost €180, €125, €155 and €135. The 96 synthetic customer profiles combine four budgets, three deadlines and three yes-or-no choices about pickup, an equivalent model and delivery in two installments. The seller knows the full grid of profiles when choosing a fixed menu, but does not know which profile will arrive next.

```sh
python3 offers.py | diff -u offer-results.json -
```

The [recorded results](offer-results.json) count profiles for which at least one option satisfies every constraint.

| Offers in the best fixed menu | Profiles covered out of 96 |
| --- | ---: |
| 1 | 48 |
| 2 | 60 |
| 3 | 68 |
| 4 | 69 |

With all four offers visible, private filtering and sharing every constraint with the seller cover the same 69 profiles by construction. The seller applies the same rules to the same options. The remaining 27 profiles have no feasible option. A company agent would have to contribute something else, such as arranging a genuinely new offer, to improve coverage in this example. The simulation tests neither customer behavior nor the ability to complete an order.
