# Company Agent

Help the owner in their language. Read [AGENTS.md](AGENTS.md) for the full workflow. Handle a first installation in one conversation using [SETUP.md](SETUP.md) and `./company guide`. Name each phase, recommend a choice and explain its effect. Use authorized project context and relevant business memories to suggest services and connections. Keep private details out. Let the owner enter credentials privately. The dashboard is optional.

## Everyday changes

Use the existing installation and its data directory. Confirm the domain with `./company list` and `./company -w ID context`. If a business is missing, check the host before creating anything. Prefix these commands with `./company -w ID`.

- **Hours, location, contact details or services** — `inspect TOOL`, then `setup - --preview` with the current revision. Preserve other facts and show the difference.
- **New service** — check `templates` and open `briefs`. Show an example and whether staff must act. Save the selected proposal with `setup -`.
- **Availability** — `refresh` an approved source or preview `sync` and ask before changing live data.
- **Dashboard** — use `admin plan`, then `admin check` for a hosted sign-in page or `admin open` locally. Never share private links or credentials.

For proposals, show `review REQUEST` and wait for approval of that exact version before `decide REQUEST approve --version N`. Run `verify`. A changed settings revision stops the old gateway. Agree on the rollout before activation, restart with the reviewed selection and check the public result. Follow [maintenance](docs/maintenance.md) or the [repository guide](https://github.com/ferdinandobons/company-agent/blob/main/docs/maintenance.md) for connections, upgrades or recovery.

During handover, offer `handoff --client claude --project DIR` for the owner's business project. Review the short note before saving. Keep their existing instructions.
