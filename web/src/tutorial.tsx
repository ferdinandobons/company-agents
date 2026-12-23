import { useState, useRef, useEffect } from "react";
import { ArrowRight, Check, ChevronDown } from "lucide-react";
import { lessons, type Chapter } from "./lessons";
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

const chapters = Object.keys(lessons) as Chapter[];

export function Tutorial({ close, start }: { close: () => void; start: Chapter }) {
  const [chapter, setChapter] = useState(start);
  const [answers, setAnswers] = useState<Partial<Record<Chapter, number>>>({});
  const title = useRef<HTMLHeadingElement>(null);
  const practice = useRef<HTMLHeadingElement>(null);
  const feedback = useRef<HTMLParagraphElement>(null);
  const lesson = lessons[chapter];
  const index = chapters.indexOf(chapter);
  const choice = answers[chapter];
  const last = index === chapters.length - 1;
  useEffect(() => {
    title.current?.focus({ preventScroll: true });
  }, [chapter]);
  const finish = () => {
    remember();
    close();
  };
  return (
    <Modal title="Getting started" close={finish} wide>
      <div className="tour-layout">
        <nav className="tour-index" aria-label="Tutorial chapters">
          {chapters.map((name, i) => (
            <button
              type="button"
              key={name}
              onClick={() => setChapter(name)}
              aria-current={chapter === name ? "step" : undefined}
            >
              <span aria-hidden="true">{i + 1}</span>
              {name}
            </button>
          ))}
        </nav>
        <label className="tour-select">
          <span className="sr">Choose a tutorial chapter</span>
          <select value={chapter} onChange={(e) => setChapter(e.target.value as Chapter)}>
            {chapters.map((name, i) => (
              <option value={name} key={name}>
                {i + 1}. {name}
              </option>
            ))}
          </select>
        </label>
        <div className="modal-body tutorial" key={chapter}>
          <div className="tour-progress">
            <span aria-hidden="true">
              {index + 1} of {chapters.length}
            </span>
            <div aria-hidden="true">
              {chapters.map((name, i) => (
                <i key={name} className={i <= index ? "filled" : ""} />
              ))}
            </div>
            <button
              type="button"
              className="link"
              onClick={() => {
                practice.current?.focus({ preventScroll: true });
                practice.current?.scrollIntoView({ block: "start" });
              }}
            >
              Try an example <ChevronDown size={14} />
            </button>
          </div>
          <div>
            <h3 tabIndex={-1} ref={title} data-focus>
              <span className="sr">
                Chapter {index + 1} of {chapters.length}. {chapter}.{" "}
              </span>
              {lesson.title}
            </h3>
            <p>{lesson.purpose}</p>
          </div>
          <ol className="tour-steps">
            {lesson.steps.map(([action, detail]) => (
              <li key={action}>
                <strong>{action}</strong>
                {detail}
              </li>
            ))}
          </ol>
          <div className="tour-example">
            <h4 ref={practice} tabIndex={-1}>
              Practice only · Nothing is saved
            </h4>
            <p>{lesson.example}</p>
            <div className="tour-options" role="group" aria-label="Try the example">
              {lesson.choices.map(([label], i) => (
                <button
                  type="button"
                  key={label}
                  aria-pressed={i === choice}
                  onClick={() => {
                    setAnswers({ ...answers, [chapter]: i });
                    requestAnimationFrame(() => feedback.current?.scrollIntoView({ block: "nearest" }));
                  }}
                >
                  {label}
                </button>
              ))}
            </div>
            <p role="status" ref={feedback}>
              {choice !== undefined && lesson.choices[choice][1]}
            </p>
          </div>
          <details
            className="tour-more"
            onToggle={(e) => {
              const more = e.currentTarget;
              if (more.open) more.scrollIntoView({ block: "nearest" });
            }}
          >
            <summary>
              {lesson.more[0]} <ChevronDown size={16} />
            </summary>
            <p>{lesson.more[1]}</p>
          </details>
        </div>
      </div>
      <div className="modal-foot tour-foot">
        {!last && (
          <button className="ghost push" onClick={finish}>
            Skip
          </button>
        )}
        {!last && <span className="tour-next">Next up · {chapters[index + 1]}</span>}
        {index > 0 && <button onClick={() => setChapter(chapters[index - 1])}>Back</button>}
        <button className="primary" onClick={() => (last ? finish() : setChapter(chapters[index + 1]))}>
          {last ? (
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
