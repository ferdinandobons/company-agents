import {
  Building2,
  Mail,
  MapPin,
  MessageSquare,
  Boxes,
  CalendarDays,
  Clock3,
  FileText,
  Package,
  Projector,
  type LucideIcon,
} from "lucide-react";
import firstRun from "../../PROMPT.txt";
import prompts from "../../company_runtime/prompts.json";
import templates from "../../company_runtime/templates.json";
import { slug, type Capability, type Details, type Question } from "./api";

export const setupPrompt = firstRun.trim();
export const extendPrompt = prompts.extend;

type Option = Question & { optional?: boolean };
type Starter = {
  id: string;
  aliases?: string[];
  name: string;
  label: string;
  icon: LucideIcon;
  match: RegExp;
  description: string;
  prompt: string;
} & (
  | { kind: "intake"; fields: Option[] }
  | { kind: "answer"; question: string; example: string; hint: string }
  | { kind: "lookup" }
);

const icons = {
  Building2,
  Mail,
  MapPin,
  MessageSquare,
  Boxes,
  CalendarDays,
  Clock3,
  FileText,
  Package,
  Projector,
};
function starter(raw: (typeof templates.common | typeof templates.specialized)[number]): Starter {
  const icon = icons[raw.icon as keyof typeof icons];
  const base = { ...raw, icon, match: new RegExp(raw.pattern, "i") };
  if (raw.kind === "intake" && "fields" in raw && raw.fields)
    return { ...base, kind: "intake", fields: raw.fields };
  if (raw.kind === "answer" && "question" in raw && raw.question && raw.example && raw.hint)
    return { ...base, kind: "answer", question: raw.question, example: raw.example, hint: raw.hint };
  if (raw.kind === "lookup") return { ...base, kind: "lookup" };
  throw new Error("Invalid setup template.");
}
export const common = templates.common.map(starter);
export const specialized = templates.specialized.map(starter);
export type { Starter };

export function matchingStarters(text: string) {
  // A hint, never a decision. A request may mention several different tasks.
  return [...common, ...specialized].filter((item) => item.match.test(text));
}

export function existingTool(item: Starter, details: Details) {
  const ids = new Set([item.id, slug(item.name), ...(item.aliases ?? [])]);
  return details.config.capabilities.find((cap) => ids.has(cap.id) || ids.has(slug(cap.name)));
}

export function newTool(item: Starter): Capability {
  const base = { id: item.id, name: item.name, description: item.description, enabled: false };
  if (item.kind === "intake")
    return {
      ...base,
      kind: item.kind,
      fields: item.fields
        .filter((f) => !f.optional)
        .map(({ key, label, example }) => ({ key, label, example })),
    };
  if (item.kind === "answer") return { ...base, kind: item.kind, answer: "" };
  const label = "Product code";
  return { ...base, kind: "lookup", label, records: [{ key: "", value: "" }] };
}
