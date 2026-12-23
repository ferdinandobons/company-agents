import { ChevronDown } from "lucide-react";
import type { Capability } from "./api";

type Connected = Extract<Capability, { kind: "connected" }>;

export function ServicePolicy({ cap, review = false }: { cap: Connected; review?: boolean }) {
  const { memory, fields, access } = cap;
  const labels = (keys: string[]) => keys.map((k) => fields.find((f) => f.key === k)?.label ?? k).join(", ");
  const sources = Object.entries(memory.carry_from);
  const aliases = fields.flatMap((f) =>
    Object.entries(f.aliases ?? {}).map(([from, to]) => ({ label: f.label, from, to })),
  );
  const optional = memory.request_hours > 0 || memory.preferences.length > 0 || sources.length > 0;
  return (
    <div className="service-policy">
      <strong>
        {access === "signed_in"
          ? "Signed-in customers"
          : access === "verified_contact"
            ? "Verified contact"
            : "Guest access"}
        {" · "}
        {cap.mode === "action" ? "Customer confirmation required" : "Read only"}
      </strong>
      <p>
        {cap.mode === "action"
          ? "After the customer confirms, this can change business records without staff review."
          : "This reads information from your business system."}{" "}
        {access !== "guest" && "Your business verifies the customer for A2A access."}
      </p>
      <details className="json" open={review && optional}>
        <summary>
          Customer data and memory <ChevronDown size={15} />
        </summary>
        <dl>
          <div>
            <dt>Conversation Memory</dt>
            <dd>Current draft for up to 1 hour or 24 messages.</dd>
          </div>
          {sources.map(([id, mapping]) => (
            <div key={id}>
              <dt>Reused from {id}</dt>
              <dd>
                {Object.entries(mapping)
                  .map(([dest, source]) => source + " → " + labels([dest]))
                  .join(", ")}
              </dd>
            </div>
          ))}
          <div>
            <dt>Request Memory</dt>
            <dd>
              {memory.request_hours
                ? "At the customer’s request, save " +
                  labels(memory.request_fields) +
                  " for up to " +
                  memory.request_hours +
                  (memory.request_hours === 1 ? " hour." : " hours.")
                : "Off"}
            </dd>
          </div>
          <div>
            <dt>Customer Preferences</dt>
            <dd>
              {memory.preferences.length
                ? "With permission, remember " +
                  labels(memory.preferences) +
                  " for 90 days after the last save."
                : "Off"}
            </dd>
          </div>
          {!!cap.outputs.length && (
            <div>
              <dt>Fields customers can see</dt>
              <dd>{cap.outputs.join(", ")}</dd>
            </div>
          )}
        </dl>
      </details>
      <details className="json">
        <summary>
          Connection details <ChevronDown size={15} />
        </summary>
        <dl>
          <div>
            <dt>Connector</dt>
            <dd>
              <code>{cap.connector}</code>
            </dd>
          </div>
          <div>
            <dt>Tool ID</dt>
            <dd>
              <code>{cap.id}</code>
            </dd>
          </div>
          <div>
            <dt>Connector build</dt>
            <dd>
              <code>{cap.build}</code>
            </dd>
          </div>
          {aliases.map(({ label, from, to }, i) => (
            <div key={i}>
              <dt>{label} alias</dt>
              <dd>
                {from} → {to}
              </dd>
            </div>
          ))}
        </dl>
        <p>Ask your coding agent to test the connection with sample data and review any changes with you.</p>
      </details>
    </div>
  );
}
