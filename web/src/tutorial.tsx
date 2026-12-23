import { useState, useRef, useEffect } from "react";
import { ArrowRight, Check, CircleCheck, Clock3, Mail, MessageSquare, Play, RotateCcw } from "lucide-react";
import { Modal } from "./ui";

// The local launcher picks a different port on each run. Remember a single
// preference on this host. No workspace, request or session data goes here.
const preference = "company_agent_tutorial_v1";
function remembered() {
  return document.cookie.split("; ").includes(preference + "=done");
}
export function needsTutorial() {
  try {
    if (remembered()) return false;
  } catch {
    /* The browser may block cookies. */
  }
  try {
    return localStorage.getItem(preference) !== "done";
  } catch {
    return true;
  }
}
function remember() {
  try {
    document.cookie =
      preference +
      "=done; Path=/; Max-Age=31536000; SameSite=Strict" +
      (location.protocol === "https:" ? "; Secure" : "");
    if (remembered()) return;
  } catch {
    /* Fall back to the current origin. */
  }
  try {
    localStorage.setItem(preference, "done");
  } catch {
    /* The tutorial still works without persistent storage. */
  }
}

const examples = [
  {
    label: "Hours",
    icon: Clock3,
    prompt: "Tell customers we open Monday to Friday, 9 am to 5 pm London time.",
    name: "Opening hours",
    effect: "Shares your approved hours with customers.",
    input: "When are you open?",
    output: "Monday to Friday, 9 am to 5 pm London time.",
    hint: "You can update the reply in Capabilities.",
  },
  {
    label: "Contact",
    icon: Mail,
    prompt: "Give customers our public email address for general questions.",
    name: "Contact details",
    effect: "Shares only the public contact details you enter.",
    input: "How do I contact your team?",
    output: "Email hello@company.example for general questions.",
    hint: "Use a public address your team checks.",
  },
  {
    label: "Message",
    icon: MessageSquare,
    prompt: "Let people leave a message for our team.",
    name: "Leave a message",
    effect: "Collects a message for staff to review in Inbox.",
    input: "Do you offer delivery?",
    output: "Ready for review. Nothing sent.",
    hint: "After you enable it, reply to requests in Inbox.",
  },
];
const steps = [
  {
    title: "Choose a task",
    text: "Tell Codex or Claude Code what people should be able to do, or pick a template here. Try an example below.",
  },
  {
    title: "Check the details",
    text: "Review what the agent will share or collect. You decide which details customers can see.",
  },
  {
    title: "Try a sample",
    text: "Test the reply before enabling a capability. You can also save a draft and finish later.",
  },
];
export function Tutorial({ close }: { close: () => void }) {
  const [index, setIndex] = useState(0);
  const [sample, setSample] = useState(examples[0]);
  const [tested, setTested] = useState(false);
  const step = steps[index];
  const title = useRef<HTMLHeadingElement>(null);
  useEffect(() => {
    title.current?.focus({ preventScroll: true });
  }, [index]);
  const finish = () => {
    remember();
    close();
  };
  return (
    <Modal title="Getting started" close={finish}>
      <div className="modal-body tutorial" key={index}>
        <div className="tour-progress" aria-hidden="true">
          <span>
            Step {index + 1} of {steps.length}
          </span>
          <div>
            {steps.map((s, i) => (
              <i key={s.title} className={i <= index ? "filled" : ""} />
            ))}
          </div>
        </div>
        <div>
          <h3 tabIndex={-1} ref={title} data-focus>
            <span className="sr">
              Step {index + 1} of {steps.length}.{" "}
            </span>
            {step.title}
          </h3>
          <p>{step.text}</p>
        </div>
        {index === 0 && (
          <div className="tour-example">
            <div className="tour-options" role="group" aria-label="Choose an example">
              {examples.map((item) => (
                <button
                  type="button"
                  aria-pressed={sample === item}
                  key={item.label}
                  onClick={() => {
                    setSample(item);
                    setTested(false);
                  }}
                >
                  <item.icon size={16} />
                  {item.label}
                </button>
              ))}
            </div>
            <p aria-live="polite">{sample.prompt}</p>
          </div>
        )}
        {index === 1 && (
          <div className="tour-example">
            <strong className="row">
              <sample.icon size={19} />
              {sample.name}
            </strong>
            <p>{sample.effect}</p>
            <span className="row tour-pass">
              <CircleCheck size={17} /> Ready to test
            </span>
          </div>
        )}
        {index === 2 && (
          <div className="tour-example">
            <strong className="row">
              <sample.icon size={19} />
              {sample.name}
            </strong>
            <p>{sample.input}</p>
            <div role="status">
              {tested ? (
                <>
                  <b className="row tour-pass">
                    <Check size={16} />
                    {sample.output}
                  </b>
                  <small>{sample.hint}</small>
                </>
              ) : (
                <button type="button" onClick={() => setTested(true)}>
                  <Play size={15} />
                  Run sample test
                </button>
              )}
            </div>
          </div>
        )}
        <small>
          {index === 2 ? (
            <>
              <RotateCcw size={14} /> Replay anytime from the quick guide.
            </>
          ) : (
            "Practice only. Your workspace stays unchanged."
          )}
        </small>
      </div>
      <div className="modal-foot tour-foot">
        {index < steps.length - 1 && (
          <button className="ghost push" onClick={finish}>
            Skip
          </button>
        )}
        {index > 0 && <button onClick={() => setIndex(index - 1)}>Back</button>}
        <button
          className="primary"
          onClick={() => (index === steps.length - 1 ? finish() : setIndex(index + 1))}
        >
          {index === steps.length - 1 ? (
            <>
              Finish <Check size={16} />
            </>
          ) : (
            <>
              Next <ArrowRight size={16} />
            </>
          )}
        </button>
      </div>
    </Modal>
  );
}
