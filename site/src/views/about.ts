import { AUTHOR, REPO_URL } from "../site-config";
import { esc } from "../util";

export async function aboutView(root: HTMLElement) {
  root.innerHTML = `
  <section class="hero"><div class="wrap">
    <p class="kicker">About</p>
    <h1>Nobody reads the fine print. So it keeps getting finer.</h1>
    <p class="dek">Policy Drift is an independent project that watches how the privacy policies and terms of service of the
      biggest consumer companies change over time, and asks a simple question about every change: who does it help?</p>
  </div></section>

  <section class="section"><div class="wrap grid-2">
    <div class="prose">
      <h2 class="prose-h">Why this exists</h2>
      <p>You agreed to a privacy policy today, probably several. You did not read them, and nobody expects you to: reading
        every policy you accept in a year would take weeks. Yet the law still treats that click as a promise you made.</p>
      <p>The problem is not one bad policy. It is the drift. A clause is softened here, a new data partner appears there,
        an AI-training permission arrives in a routine “we’ve updated our terms” email. No single change makes the news.
        Ten years of them add up to a different deal than the one you signed up for.</p>
      <p>Policy Drift puts those years side by side, so anyone can see what changed, when, and in whose favor.</p>
    </div>
    <div>
      <div class="byline-box">
        <div class="label">Who is behind it</div>
        <p class="byline-name">${esc(AUTHOR.name)}</p>
        <p class="byline-line">${esc(AUTHOR.line)}</p>
        <p class="byline-why">I started this because “notice and consent”, the idea that reading a policy and clicking
          <i>agree</i> makes a fair contract, only works if someone is actually reading. I wanted a record that a regular person,
          a journalist or a researcher could check, instead of taking any company’s word, or mine, for it.</p>
        <p class="small"><a href="${AUTHOR.linkedin}" target="_blank" rel="noopener">LinkedIn</a> · <a href="${AUTHOR.github}" target="_blank" rel="noopener">GitHub</a></p>
      </div>
      <div class="pull-quote">Every change is shown in the company’s own words, old next to new. The verdict is a judgment you are invited to disagree with.</div>
    </div>
  </div></section>

  <section class="section"><div class="wrap">
    <div class="section-head"><h2>Read more</h2></div>
    <div class="link-cards">
      <a class="link-card" href="#/about/how-it-works"><span class="label">The method</span><b>How it works</b>
        <span>Where the old policies come from, how changes are found and rated, and what the ratings can’t tell you.</span></a>
      <a class="link-card" href="#/community"><span class="label">Get involved</span><b>Community</b>
        <span>Request a company, argue with a verdict, or join the discussion.</span></a>
      <a class="link-card" href="${REPO_URL}" target="_blank" rel="noopener"><span class="label">Open source</span><b>Code & data</b>
        <span>Every script, prompt and result is public on GitHub.</span></a>
    </div>
  </div></section>`;
}
