/** Editable site copy and community settings. Nothing secret belongs here: this file ships to the browser. */

export const AUTHOR = {
  // Shown on the About page (from the LinkedIn headline).
  name: "Bilgehan Gul",
  line: "PhD in Cybersecurity Engineering, George Mason University (Fairfax, Virginia). Researches where AI and cybersecurity intersect.",
  github: "https://github.com/bilgehangul",
  linkedin: "https://www.linkedin.com/in/bilgehangul/",
};

export const REPO_URL = "https://github.com/bilgehangul/policydrift";

/**
 * General forum = GitHub Discussions, embedded with giscus (https://giscus.app).
 * To switch it on: enable Discussions on the repo, install the giscus GitHub app on it,
 * then paste the category id that giscus.app shows into `categoryId`.
 * Until then the Community page links to the repo instead of embedding the thread.
 */
export const GISCUS = {
  repo: "bilgehangul/policydrift",
  repoId: "R_kgDOWREfQQ",
  category: "General",
  categoryId: "DIC_kwDOWREfQc4DNXIB",
};
