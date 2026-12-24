# Product review

The acceptance test for a new owner is simple. Open a clean copy, describe the business and tasks in one conversation, review exact examples, then ask for verification. A website, a model subscription and an admin account are separate choices.

## Findings and changes

| Priority | What went wrong | Change and how to check |
| --- | --- | --- |
| Critical | A fresh checkout could write a plan but had no running customer service or admin UI. | The [launcher](../companyagents) installs the runtime and uses the built dashboard. [Clean installation](../scripts/clean_install.py) starts without any private workspace, UI build tools or saved credentials. |
| High | Asking a new owner to list tools assumed they knew which questions their company agent could answer. | The [setup request](../PROMPT.txt) asks the coding agent to use relevant project context and available business memories, propose useful connections and separate ideas from selections. The catalog pairs each template with a customer question and its minimum source. The tests verify prompt delivery. The quality of suggestions still depends on the coding agent and the context the owner shares. |
| High | Repeat setup could select a sample after a refresh, lose a custom host or save an empty business before a bad example failed. | Setup matches the exact domain and keeps the selected workspace in the handoff. Preview runs the examples first. [Setup tests](../runtime_tests/test_onboarding.py) cover missing information, overlapping businesses, retries and changes awaiting approval. [Browser checks](../web/check.mjs) exercise the UI. |
| High | A route or field could change under the same operation name without invalidating the plan. A public list could change after testing. | The [planner](../company_agent.py) compares the original exports. The [store](../company_runtime/store.py) binds a list update to its reviewed contents, checks affected examples and invalidates outdated proposals. See [planner](../tests/test_setup.py) and [list tests](../runtime_tests/test_data.py). |
| High | A successful preview could be mistaken for an order, a real booking or a published service. A retry could leave the customer unsure what reached staff. | Website requests require a second, explicit confirmation. The receipt allows a customer to read the team's answer. [Gateway tests](../runtime_tests/test_gateway.py) cover discovery, confirmation, retries, expiry and channel handling. Staff must still make the business decision. |
| High | Sharing the setup console or a private link to reach a phone would give access beyond one business. | The [admin service](../company_runtime/owner.py) separates one business from the operator console. The first owner chooses credentials privately. [Admin tests](../runtime_tests/test_admin.py) cover enrollment, sign-in, session boundaries and recovery. Public access still requires a dedicated HTTPS host. |
| Medium | Common requests took too much manual configuration. A negative quantity or reversed dates could pass through a template. | [Templates](../company_runtime/templates.json) cover answers, lists and staff requests. Typed inputs handle quantities and dates. A coding agent can also propose custom fields and examples in the same conversation. |
| Medium | A model or browser could appear responsible for work that was performed by a different component. | [Verification](../company_runtime/verification.py) names the interfaces tested and reports model calls and external access separately. [Model tests](../runtime_tests/test_models.py) use controlled responses. A channel label describes a route and does not establish who operated the client. |

## Setup and ongoing changes

- **Starting with no tools.** The [launcher](../companyagents) can prepare Python and locked packages on supported systems. The [first request](../PROMPT.txt) is readable before installation. Your coding agent can [download the public project](../SETUP.md#start-with-an-empty-computer) without a GitHub account.
- **Returning to the right business.** [The handoff](../company_runtime/handoff.py) offers a reviewed note for Codex, Claude Code or Gemini CLI. The [clean installation test](../scripts/clean_install.py) changes hours in the same workspace and checks the previous answer before approval.
- **Data freshness.** A repeat refresh can change approved values from the same export. A stale list stops answering. [Data tests](../runtime_tests/test_data.py) also cover a retry to a separate private staff queue. Real upstream data quality and downstream delivery need validation at each business.
- **Server reliability.** [Installation tests](../runtime_tests/test_installation.py) check the launcher's checksum failure, owner setup, generated services, reuse of approved public settings and preservation of existing project rules. [Customer tests](../runtime_tests/test_gateway.py) cover quick restarts, structured reads during model outages and provider mismatches. Verify the actual proxy and restart policy at deployment.

## What the tests cover

- [Installation](../runtime_tests/test_installation.py) and [readiness](../runtime_tests/test_readiness.py) distinguish local checks, optional business probes, model checks and a public site check. A skipped check is still unverified.
- [Discovery](../runtime_tests/test_discovery.py) and [catalog checks](../runtime_tests/test_agent_catalog.py) cover a shared domain, a separate gateway, additional agents and preserving unrelated resources. Static markup alone cannot predict client behavior.
- [A2A](../runtime_tests/test_a2a_binding.py), [Poppy](../runtime_tests/test_poppy_lifecycle.py) and [browser checks](../web/check.mjs) cover a request, consent, retries and different access paths. Check the [implemented protocol limits](protocols.md) before choosing a client.
- [Customer access](../runtime_tests/test_customer_access.py) and [memory](../runtime_tests/test_customer_memory.py) cover separate customers, changed permissions, saved requests and expired offers. Verify the customer’s actual identity provider and authorization rules separately.
- [Field checks](../runtime_tests/test_field_text.py) cover names, quantities and dates in English and Italian. [Conversation tests](evaluation.md) let you check the actual model separately with fictional requests.
- [Backups and recovery](../runtime_tests/test_maintenance.py) check a separate restore destination. Practice recovery with the business and protect the backup.
- [Live edits](../runtime_tests/test_gateway.py) preserve conversations across approved value changes and private drafts. Verify restarts separately for new permissions, tools and connections.
- [Interrupted actions](../runtime_tests/test_adapters.py) cover lost replies, repeated confirmations, status checks and changes to a connection during review. A real integration still needs a durable business record and an idempotency key.
- [Release checks](../runtime_tests/test_updates.py) cover opt-in, offline behavior, cached results and overlapping requests. The operator controls the switch to new code.

## What still needs a pilot

1. **Discovery.** Give the customer’s AI agent a task and the business name. In a separate test, give only the task and area. Try the website link or guide URL separately if needed. Record whether it found the card, called a tool and returned a receipt. A page visit alone proves none of those steps. Compare the server route and inbox record with what the customer’s AI agent reported.
2. **Fulfilment.** Pick one business whose team can answer requests through the inbox. Measure time to the first approved service, abandoned steps and time to the first staff reply. A live booking requires an adapter to the authoritative calendar, including its availability and duplicate rules.
3. **Operation.** Rehearse a restart, restore from backup, account recovery and a change to an approved list on the intended host. Review retention, HTTPS, traffic limits and model costs before exposure. The current deployment targets one persistent host and one owner per workspace.
4. **Distribution.** Include the [Apache License 2.0](../LICENSE) and [third-party notices](README.md#notices) when you package the software.

Run [the checks](development.md) to reproduce the local evidence. Tests create disposable fictional businesses. They do not publish DNS records, change hosting, send real messages or verify a paid provider account.
