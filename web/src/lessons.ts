import type { View } from "./api";

export type Chapter = "Overview" | View | "Going live";

type Lesson = {
  title: string;
  purpose: string;
  steps: [string, string][];
  example: string;
  choices: [string, string][];
  more: [string, string];
};

// Each lesson can stand alone when opened from the current page's quick guide.
export const lessons: Record<Chapter, Lesson> = {
  Overview: {
    title: "Meet your company agent",
    purpose:
      "Customers can use their own AI agent to ask your business a question or get something done. You choose which answers and actions to offer.",
    steps: [
      [
        "Start with your business",
        "On first setup, choose Copy instructions and paste them into your coding agent. If you already have a workspace, open it by name and domain. Ask your coding agent to locate a missing workspace before creating another.",
      ],
      [
        "Know which agent does what",
        "Your coding agent installs and connects the software. Your company agent answers the customer’s AI agent using the services you approve.",
      ],
      [
        "Use the dashboard when it helps",
        "Review changes, test answers and handle staff requests here. Your coding agent can also manage the whole setup.",
      ],
    ],
    example: "A customer asks their AI agent, “Can I rent two projectors this weekend?” What happens next?",
    choices: [
      [
        "With a staff inbox",
        "Your company agent collects the details. The customer confirms the request and gets a receipt. Your team still needs to reply.",
      ],
      [
        "With a rental system",
        "An approved connection can check stock and return a quote. Only after the customer confirms can your system place the order.",
      ],
    ],
    more: [
      "How to follow this guide",
      "Take your time. Choose Next or pick any chapter. Try both answers in each example. On a phone, choose Setup, Capabilities or Inbox at the bottom. Open Menu for the other pages. The question mark lets you return to any lesson.",
    ],
  },
  "Company agent setup": {
    title: "Describe what customers need",
    purpose:
      "This is your starting page. Check the version and the suggested next step. A setup request is a task for your coding agent.",
    steps: [
      [
        "Create request",
        "Describe the result you want or start from an example. Leave out passwords, API keys and personal data.",
      ],
      [
        "Copy instructions",
        "Paste the instructions into the coding agent that has access to this installation. It will ask questions or prepare a proposal. You can close the request and come back.",
      ],
      [
        "Review proposal",
        "Check the facts, fields, access and results. Request changes if anything is wrong. Approve only the version you reviewed.",
      ],
      [
        "Enable on this server",
        "Check the effect before you approve. A new value in a published answer goes live immediately. A new service needs a separate review of website access in Connections.",
      ],
    ],
    example: "“Let customers rent projectors.” Which part do you want to set up first?",
    choices: [
      [
        "Collect requests",
        "Ask for dates, quantity and equipment. Send confirmed requests to Inbox. Tell customers that stock still needs to be checked.",
      ],
      [
        "Check availability",
        "Ask your coding agent to connect just the stock lookup. Confirm which fields may be shared. Start with read-only access.",
      ],
    ],
    more: [
      "What if the request is waiting?",
      "Open Setup requests to copy the instructions again. Look under Needs your attention for questions. After Save answer or Request changes, ask your coding agent to continue the same request. If settings or data changed, choose Run tests again and review the new results.",
    ],
  },
  Capabilities: {
    title: "Test a service before enabling it",
    purpose:
      "A capability is one thing your company agent can do. Select a service to see its test panel. On a phone, tap the service name.",
    steps: [
      [
        "Check access",
        "A guest can use the service without signing in. Other services require a verified contact or a signed-in customer. Your business checks their identity.",
      ],
      [
        "Run test",
        "Use sample values to check an answer, a list lookup or a staff request. Sending a test to Inbox is a separate step that saves a real entry.",
      ],
      [
        "Check fields",
        "For a connected service, this validates the inputs. Ask your coding agent to test the connection and permissions separately.",
      ],
      [
        "Enable locally",
        "Save draft keeps a new service private. Enable locally makes it available on this server. If you see Save and disable, it turns off an existing service. Plan the restart before you disable it.",
      ],
      [
        "Change an existing service",
        "Open the … menu and choose Edit capability. Test the change and choose Save changes for an enabled service. For a connected service, ask your coding agent to update it.",
      ],
    ],
    example: "A customer asks for two projectors. Try a sample stock check.",
    choices: [
      [
        "Run sample test",
        "One projector is available on Saturday. Both are free on Sunday. The customer can change the date before requesting a quote. No order has been placed.",
      ],
      [
        "Review memory",
        "The current draft can keep dates and quantity for up to one hour or 24 messages. Saving a request for later requires the customer’s permission and a configured time limit.",
      ],
    ],
    more: [
      "What can the agent remember?",
      "Conversation Memory holds the current draft. Request Memory can keep selected fields for 1 to 720 hours when requested. Customer Preferences can remember a signed-in customer’s chosen options for up to 90 days after the last save. Inspect the fields and retention rules before approving a connection.",
    ],
  },
  Inbox: {
    title: "Reply to requests for your team",
    purpose:
      "Inbox holds confirmed staff requests and your replies. Automated orders belong in the connected business system.",
    steps: [
      [
        "Open a pending request",
        "Review the date, channel and submitted details. Check availability or other facts in your own system before promising anything.",
      ],
      [
        "Answer or decline",
        "Choose a decision and write a clear reply. Anyone with the private receipt can read it. Leave out sensitive information.",
      ],
      [
        "Save reply",
        "Check your wording before confirming. The reply is final. The customer’s AI agent can check it using the receipt. Saving does not send an email or place an order.",
      ],
    ],
    example: "The customer wants two projectors on Saturday. Your team can only supply one. Try a reply.",
    choices: [
      [
        "Offer Sunday",
        "“We have one on Saturday or two on Sunday. Please send a new request if you prefer Sunday.” The customer can read the reply with the receipt.",
      ],
      [
        "Decline",
        "“We can’t supply two projectors on Saturday.” The receipt shows the request was declined.",
      ],
    ],
    more: [
      "What happens if I pause or remove something?",
      "Open the … menu in Capabilities. Pause requests stops new submissions and keeps receipts available after restart. Disable also blocks receipt checks. In Inbox, Remove request permanently deletes the completed request, reply and linked conversation. Its receipt stops working.",
    ],
  },
  Connections: {
    title: "Choose how customers reach you",
    purpose:
      "Review the website example and the tools enabled on your server. Only a separate, approved deployment makes selected tools public.",
    steps: [
      [
        "Website access",
        "Enable a service first, then choose Copy request for coding agent. Review the exact host, services, customer access and costs before publishing.",
      ],
      [
        "Website files and A2A",
        "A compatible AI agent can read the Agent Card and contact your company agent directly. An optional “For AI assistants” link helps it find the guide.",
      ],
      [
        "Business systems",
        "Ask your coding agent to connect approved operations. For an exported list, check the last update and expiry under Synced lists.",
      ],
      [
        "Actions awaiting a result",
        "If a connection drops after approval, check the result before trying again. Copy the instructions for your coding agent to check guest actions. For private actions, the same customer must verify their identity again. If the connection changed, ask your team to check the original system.",
      ],
      [
        "Business sources",
        "Importing metadata lists available operations. It grants no access to live business records.",
      ],
    ],
    example:
      "The rental business has a website. Both options need an always-on server with HTTPS. What can the website host do?",
    choices: [
      [
        "Can route requests",
        "Keep the same domain. Leave the homepage in place. Route the approved paths, including /agent and the four public discovery files, over HTTPS.",
      ],
      [
        "Can upload files",
        "Use an approved agent subdomain and upload the four public discovery files to the main site. Keep the rest of the hosting bundle private.",
      ],
    ],
    more: [
      "Which links and protocols matter?",
      "One main Agent Card describes the business. Departments can have their own cards and explicit listings. The two catalogs help discovery. A Poppy manifest may simply point to A2A. Signed sessions need separate setup. WebMCP depends on browser support. A local MCP client is optional.",
    ],
  },
  History: {
    title: "Review and recover a configuration",
    purpose:
      "History lists the last 50 versions. Use the date, change summary and source to find the version you want.",
    steps: [
      [
        "Check the current version",
        "Compare the change summary with what your coding agent prepared. Save a private backup before a live change.",
      ],
      [
        "Check the impact",
        "Private drafts leave conversations open. A change to an answer or existing lookup value reaches customers immediately. Plan a restart before changing the business, active tools, permissions or connections.",
      ],
      [
        "Restore",
        "Restoring creates a new version with the previous settings and tools. A change to answer values applies immediately. Recheck access and plan a restart for changes to tools, connections or permissions.",
      ],
    ],
    example: "An update changed the rental terms. What will restoring the previous version do?",
    choices: [
      [
        "Settings and tools",
        "The earlier configuration becomes a new version. Review the terms and check that its business connection still works before updating the website.",
      ],
      [
        "Customer records",
        "Inbox entries, synced data and orders in the rental system stay as they are. Restoring the configuration does not cancel a rental.",
      ],
    ],
    more: [
      "Why check before restoring?",
      "An older service may depend on a different connector or data source. Restoring different permissions or tools ends previous conversations and makes earlier saved requests and preferences unavailable. Keep a separate backup of your business data.",
    ],
  },
  Settings: {
    title: "Manage your domain, sign-in and model",
    purpose:
      "Check the business name and exact website domain. The agent host appears under Advanced settings. Saving leaves your DNS and website routes unchanged.",
    steps: [
      [
        "Admin access",
        "Set your email and password privately on the server. Use the private setup page or the terminal. Add a passkey on the address you will use. A localhost passkey works only there.",
      ],
      [
        "AI model",
        "Direct tool calls work without a model. A local model or DeepSeek can help with free-text questions. Set up the provider privately on the server.",
      ],
      [
        "Try a question",
        "With a model and a guest service enabled, review what will be shared. Use fictional data. Each DeepSeek test can spend a paid call.",
      ],
      [
        "Export JSON",
        "Keep this settings file private. It contains configuration and may include business data. Back up the full workspace separately.",
      ],
      [
        "Software updates",
        "Check now asks GitHub for the latest stable release. Repeated checks within a minute reuse the result. Daily checks are optional. If there is a new release, review the notes and copy the update request. Your coding agent can prepare a backup and test the upgrade before you approve the switch.",
      ],
    ],
    example: "A customer asks when the rental desk opens. How should the agent handle it?",
    choices: [
      [
        "Direct tool",
        "A caller that knows the opening hours tool can ask it directly. No AI model call is needed.",
      ],
      [
        "Free-text question",
        "The model can choose the service. If you use DeepSeek for this preview, it receives the question and details of enabled guest services, including unpublished ones.",
      ],
    ],
    more: [
      "How do I sign in from a phone?",
      "Ask your coding agent for the verified HTTPS admin address. Sign in with email and password. Choose Menu → Settings → Admin access → Add passkey. An admin account or recurring export can lock the business domain. Ask your coding agent to review any domain change.",
    ],
  },
  "Going live": {
    title: "Verify what customers can actually do",
    purpose:
      "A successful local test is one part of the rollout. Ask your coding agent to show the results for each stage.",
    steps: [
      [
        "Before publication",
        "Review the services, public fields, memory, costs and website address. Agree on a backup, restart and recovery plan.",
      ],
      [
        "After publication",
        "Check the public Agent Card, discovery files, guide and approved tools over HTTPS. Confirm the admin page stays separate.",
      ],
      [
        "Test the complete journey",
        "Use a test system. Ask for two projectors, change the dates, review the quote and confirm once. Check that the backend saved one order.",
      ],
    ],
    example: "The agent says the request was received. Is the rental booked?",
    choices: [
      [
        "Staff receipt",
        "The team still needs to review the request. The customer can check for a reply with the receipt.",
      ],
      [
        "Confirmed order",
        "Look for a final confirmation and the order in your rental system. If the result is uncertain, check its status instead of submitting another order.",
      ],
    ],
    more: [
      "Where should I go next?",
      "If you are starting from scratch, copy the setup prompt into your coding agent. For an existing business, open Company agent setup and follow the next step. Use the question mark on any page to reopen its lesson or replay the full tutorial.",
    ],
  },
};
