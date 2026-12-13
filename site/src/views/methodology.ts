import { marked } from "marked";
import { loadMethodology, loadSummary } from "../data";
import { REPO_URL } from "../site-config";
import { esc } from "../util";

const STEPS: [string, string][] = [
  ["Dig up the old versions",
    "The Internet Archive’s Wayback Machine has been saving copies of web pages for decades. For each company we take the last saved copy of its privacy policy and terms of service from every year."],
  ["Clean the text",
    "We strip menus, cookie banners and footers so only the policy itself remains. Pages the archive could not capture properly are flagged, not guessed at."],
  ["Find real changes",
    "Copies with the same text are merged into one version. A fixed typo or a new date is not a change; a new sentence is."],
  ["Rate every change",
    "An AI model reads each changed passage, old and new side by side, and rates it worse, neutral or better for users, with a severity and the exact quote it relied on."],
  ["Check the checker",
    "Every quote is matched against the source text automatically, a share of ratings is re-run to test consistency, and a sample is reviewed by a human expert."],
  ["Let readers push back",
    "Every rating has a vote button. Where readers and the model disagree, that disagreement is shown, not hidden."],
];

export async function methodologyView(root: HTMLElement) {
  const [md, s] = await Promise.all([loadMethodology(), loadSummary()]);
  const full = md ? await marked.parse(md.replace(/<!--[\s\S]*?-->/g, "")) : "";
  const from = esc(s.study_window.from.slice(0, 4)), to = esc(s.study_window.to.slice(0, 4));
  root.innerHTML = `
  <section class="hero"><div class="wrap">
    <p class="crumbs"><a href="#/about">About</a> / How it works</p>
    <p class="kicker">How it works</p>
    <h1>Ten years of fine print, read line by line.</h1>
    <p class="dek">From archived web pages (${from}–${to}) to a rated list of changes, in six steps.</p>
  </div></section>

  <section class="section"><div class="wrap">
    <ol class="steps">${STEPS.map(([h, p], i) => `<li><span class="step-n">${i + 1}</span><div><h3>${h}</h3><p>${p}</p></div></li>`).join("")}</ol>
  </div></section>

  <section class="section"><div class="wrap grid-2">
    <div>
      <p class="kicker">Limits</p><h2>What a rating is, and isn’t</h2>
      <ul class="plain-list">
        <li>It is a judgment about the text, not legal advice and not a finding about what a company actually does.</li>
        <li>One snapshot per year means a clause added and removed within the same year can be missed.</li>
        <li>Some pages only load in a browser and were never archived properly. Those years are marked as gaps.</li>
        <li>The archive may sometimes have saved a regional version of a page. Odd jumps are flagged for review.</li>
      </ul>
    </div>
    <div>
      <p class="kicker">Open to collaboration</p><h2>Help make it better</h2>
      <p class="section-sub">This is an open project. If you work on privacy, law, policy, data or the web, there is room for you.</p>
      <ul class="plain-list">
        <li><b>Researchers:</b> the full dataset of versions, diffs and ratings is public. Use it, cite it, or propose a joint study.</li>
        <li><b>Legal and policy experts:</b> help review ratings so the expert check covers more of the data.</li>
        <li><b>Developers:</b> better text extraction, more sources, better charts. Pull requests welcome.</li>
      </ul>
      <p><a class="btn" href="${REPO_URL}" target="_blank" rel="noopener">Code & data on GitHub</a>
        <a class="btn" href="#/community" style="margin-left:8px">Community</a></p>
    </div>
  </div></section>

  ${full ? `<section class="section"><div class="wrap"><div class="section-head"><h2>Full methodology</h2></div><div class="prose">${full}</div></div></section>` : ""}

  <section class="section"><div class="wrap">
    <div class="coverage-note">Model: ${esc(s.model ?? "—")} · prompt version ${esc(s.prompt_version ?? "—")} ·
      data generated ${esc(s.generated_at.slice(0, 10))}${s.validation?.kappa != null ? ` · expert agreement (Cohen’s κ) ${s.validation.kappa.toFixed(2)}` : ""}</div>
  </div></section>`;
}
