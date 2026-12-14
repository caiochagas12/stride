import {
  ArrowRight,
  Check,
  CheckCircle2,
  ChevronRight,
  Clock3,
  ShieldCheck,
} from "lucide-react";
import "./stride-landing.css";

const sets = [
  { number: "01", weight: "80 kg", reps: "10", rir: "1", complete: true },
  { number: "02", weight: "80 kg", reps: "9", rir: "0", complete: true },
  { number: "03", weight: "80 kg", reps: "8", rir: "0", complete: false },
] as const;

const evidence = [
  ["Comparable sessions", "3"],
  ["Target range", "6–10 reps"],
  ["Known RIR", "1, 0, 0"],
] as const;

const steps = [
  ["01", "Record the session", "Log load, reps, RIR, and the rest between sets."],
  ["02", "Check the record", "Compare like-for-like sessions and keep unknown data unknown."],
  ["03", "Approve the next move", "Review the reason before a routine changes."],
] as const;

const questions = [
  ["Does Stride change the workout automatically?", "No. A proposed change stays pending until you or your coach approve it."],
  ["What happens when RIR is missing?", "Stride keeps it as unknown. It does not turn missing RIR into zero."],
  ["Can a coach review the reason behind a suggestion?", "Yes. The review shows the records and limits used to support the suggestion."],
  ["Can I use the app while training?", "The workout screen is made for phone use, with large fields, rest timers, and one set at a time."],
] as const;

function ProductDashboard() {
  return <div className="product-dashboard" aria-label="Illustrative Stride dashboard">
    <div className="product-dashboard-body">
      <aside className="product-sidebar" aria-hidden="true">
        <strong><img src="/stride-mark.svg" alt="" /> stride.</strong>
        <span className="active">Workout</span>
        <span>Progress</span>
        <span>Agent</span>
      </aside>
      <section className="product-workspace">
        <header><h2>A: Push</h2></header>
        <div className="product-workspace-grid">
          <article className="product-session-card">
            <div className="product-exercise-heading"><h3>Bench Press</h3><span>3 × 6–10</span></div>
            <div className="product-set-head"><span>SET</span><span>LOAD</span><span>REPS</span><span>RIR</span><span /></div>
            {sets.map((set) => <div className={`product-set ${set.complete ? "complete" : ""}`} key={set.number}>
              <span>{set.number}</span><strong>{set.weight}</strong><strong>{set.reps}</strong><strong>{set.rir}</strong><Check aria-label={set.complete ? "Completed set" : "Pending set"} />
            </div>)}
            <div className="product-timer"><Clock3 /><span>Rest timer</span><strong>02:14</strong></div>
          </article>
          <aside className="product-review-card">
            <h3>Keep 80 kg</h3>
            <span>The last set fell below target after two sets reached RIR 0.</span>
            <dl>{evidence.map(([label, value]) => <div key={label}><dt>{label}</dt><dd>{value}</dd></div>)}</dl>
            <small>Routine changes need approval.</small>
          </aside>
        </div>
      </section>
    </div>
  </div>;
}

function PhonePreview() {
  return <div className="phone-preview" aria-label="Illustrative mobile workout screen">
    <div className="phone-frame"><div className="phone-island" /><div className="phone-screen">
      <header><span><img src="/stride-mark.svg" alt="" /> stride.</span></header>
      <section className="phone-routine"><h3>A: Push</h3><span>5 exercises · 13 sets</span></section>
      <section className="phone-current"><h4>Bench Press</h4><span>1 of 5</span></section>
      {sets.map((set) => <div className={`phone-set ${set.complete ? "complete" : ""}`} key={set.number}>
        <span>{set.number}</span><strong>{set.weight}</strong><strong>{set.reps} reps</strong><strong>RIR {set.rir}</strong><Check />
      </div>)}
      <div className="phone-rest"><Clock3 /><span>Rest</span><strong>02:14</strong></div>
      <nav aria-label="Illustrative mobile navigation"><span className="selected">Workout</span><span>Progress</span><span>Agent</span></nav>
    </div></div>
    <article className="phone-float phone-float-left"><CheckCircle2 /><strong>80 kg × 9</strong></article>
    <article className="phone-float phone-float-right"><ShieldCheck /><strong>Evidence linked</strong></article>
  </div>;
}

export function StrideLanding() {
  return <main className="stride-landing" id="top">
    <header className="landing-header"><nav className="landing-nav" aria-label="Stride navigation">
      <a className="landing-brand" href="#top" aria-label="Stride home"><img src="/stride-mark.svg" alt="" /><span>stride<span>.</span></span></a>
      <div className="landing-nav-links"><a href="#how-it-works">How it works</a><a href="#for-coaches">For coaches</a><a href="#faq">FAQ</a></div>
      <a className="landing-open-app" href="/app">Open app <ArrowRight /></a>
    </nav></header>

    <section className="landing-hero" aria-labelledby="hero-title">
      <div className="landing-hero-copy">
        <h1 id="hero-title">Workout logs with<br /><em>evidence for</em><br />the next decision.</h1>
        <p className="landing-lede">Stride records what happened in the session, then turns it into a coaching suggestion with the evidence visible before anything changes.</p>
        <div className="landing-actions"><a className="landing-primary" href="/app">Open Stride <ArrowRight /></a><a className="landing-text-action" href="#how-it-works">See the process <ChevronRight /></a></div>
      </div>
      <div className="landing-dashboard-wrap"><ProductDashboard /></div>
    </section>

    <section className="landing-problem" aria-labelledby="problem-title">
      <div><h2 id="problem-title">Compare sessions before<br />changing the plan.</h2></div>
      <div className="landing-problem-copy"><p>One session can show a hard day. A sequence of comparable sessions can show whether to keep the plan, make a small change, or wait for better evidence.</p><a href="#how-it-works">See how Stride reads the record <ArrowRight /></a></div>
    </section>

    <section className="landing-process" id="how-it-works" aria-labelledby="process-title">
      <div><h2 id="process-title">A review built from<br />the workout record.</h2></div>
      <div className="landing-process-layout">
        <ol className="landing-steps">{steps.map(([number, title, description]) => <li key={number}><span>{number}</span><div><h3>{title}</h3><p>{description}</p></div></li>)}</ol>
        <div className="process-preview"><h3>Keep the load.<br />Review again next week.</h3><p>Bench Press stayed within the planned range in two sets. The third set was below target at RIR 0, so the record does not support adding load yet.</p><dl>{evidence.map(([label, value]) => <div key={label}><dt>{label}</dt><dd>{value}</dd></div>)}</dl><small>A proposal waits for approval.</small></div>
      </div>
    </section>

    <section className="landing-mobile-story" id="for-coaches" aria-labelledby="mobile-title">
      <div className="landing-mobile-copy"><h2 id="mobile-title">Log each set<br />while you train.</h2><p>Capture a set as you go. Review it later with the session record attached.</p><ul><li>Work one set at a time</li><li>Start the planned rest timer</li><li>Keep logged and planned values separate</li></ul></div>
      <PhonePreview />
      <aside className="landing-coach-note"><h3>Review the reason for each suggestion.</h3><span>Compare the exercise, load convention, reps, RIR, and approved plan before proposing a change.</span></aside>
    </section>

    <section className="landing-decision" aria-labelledby="decision-title">
      <div><h2 id="decision-title">Review the evidence<br />before a change.</h2></div>
      <article className="decision-card"><h3>Keep 80 kg</h3><p>Do not increase the load yet. The last set was below target and RIR was 0 in two completed sets.</p><aside><span><strong>Check next session</strong>Complete all working sets inside 6–10 reps without repeated RIR 0.</span></aside></article>
    </section>

    <section className="landing-faq" id="faq" aria-labelledby="faq-title"><div><h2 id="faq-title">Questions about<br />the workout record.</h2></div><div>{questions.map(([question, answer]) => <details key={question}><summary>{question}<ChevronRight /></summary><p>{answer}</p></details>)}</div></section>
    <section className="landing-final-cta" aria-labelledby="cta-title"><h2 id="cta-title">Log a workout<br /><em>in Stride.</em></h2><a className="landing-primary" href="/app">Open Stride <ArrowRight /></a></section>
    <footer className="landing-footer"><a className="landing-brand" href="#top"><img src="/stride-mark.svg" alt="" /><span>stride<span>.</span></span></a><span>Workout records for coach reviews.</span></footer>
  </main>;
}
