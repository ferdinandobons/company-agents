# Changelog

## [0.1.0](https://github.com/ferdinandobons/company-agents/releases/tag/v0.1.0) · 2026-12-24

Company Agents lets your customers ask questions and get things done through their own AI agents. You choose which services to share, connect and publish on your server.

### Get started

- Give the [setup prompt](https://github.com/ferdinandobons/company-agents/blob/v0.1.0/README.md#set-up-your-business) to your coding agent. You can also follow the manual steps there.
- Try the fictional business without a paid AI account. Use direct tools, a local model or an approved DeepSeek connection.
- Publish approved services on your domain. Compatible clients can use A2A. WebMCP and signed Poppy sessions support guest services. Private services require A2A and verification by your business.
- Use the optional dashboard for guided setup, approvals and a tour you can replay.

### Keep the service running

- Private drafts and approved edits to answers or existing lookup values keep conversations open. Changes to the list of active services, their fields, permissions or connections require a planned restart.
- Ask for the status of an interrupted action without sending it twice. For a connected action, your business system must store the result and recognize the original operation ID. Use `operations` to see which actions still need a check.
- Preview a settings restore before applying it. Check for new releases in Settings or with `./companyagents -w ID updates --check`. Daily checks are opt-in. You approve each software upgrade.

### Upgrading from a development checkout

Follow the [backup, test and recovery steps](https://github.com/ferdinandobons/company-agents/blob/v0.1.0/docs/maintenance.md#update-the-software) before opening existing data. The first regular command can migrate a workspace to database version 8. Keep the previous installation and a matching backup. Plan a restart, check the original adapters and verify your public services after the switch.
