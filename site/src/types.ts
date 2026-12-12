/**
 * JSON data contract between the pipeline (`python run.py export-site`) and the site.
 * Files live in site/public/data/. See site/DATA_CONTRACT.md for field notes.
 * Bump CONTRACT_VERSION when a breaking change is made on either side.
 */
export const CONTRACT_VERSION = 1;

export type Impact = "worse" | "neutral" | "better";
export type Verdict = Impact | "mixed";
export type DocType = "privacy" | "terms";

export interface ImpactCounts {
  worse: number;
  neutral: number;
  better: number;
}

/** data/summary.json */
export interface Summary {
  contract_version: number;
  generated_at: string;          // ISO datetime
  sample: boolean;               // true = fabricated design-preview data, never real findings
  scope: "pilot" | "full";
  model: string | null;
  prompt_version: string | null;
  study_window: { from: string; to: string };   // ISO dates
  totals: { companies: number; documents: number; versions: number; substantive_changes: number };
  impact: ImpactCounts;          // substantive changes only
  by_year: { year: number; changes: number; ai_training_changes: number }[];
  by_sector: ({ sector: string } & ImpactCounts)[];
  worse_by_category: { category: string; n: number }[];
  ai_by_quarter: { quarter: string; n: number }[];       // "2023Q3"
  heatmap: { company_id: string; year: number; n: number }[];  // version changes per company-year
  reading_time: { minutes_start: number; minutes_now: number; start_year: number; docs_compared: number } | null;
  validation: { kappa: number | null; n_labeled: number; grounding_pass_rate: number | null } | null;
  headline_examples: string[];   // change ids featured on the home page
}

/** data/companies.json : one entry per company */
export interface CompanyIndexEntry {
  id: string;
  name: string;
  sector: string;
  docs: {
    doc_type: DocType;
    coverage_flag: string;       // ok | starts_YYYY | ends_YYYY-MM | thin | no_archive_data
    n_versions: number;
    words_first: number | null;
    words_last: number | null;
  }[];
  n_changes: number;             // substantive changes, both docs
  impact: ImpactCounts;
  last_change: string | null;    // ISO date of most recent version
}

/** data/companies/<id>.json */
export interface CompanyDetail {
  id: string;
  name: string;
  sector: string;
  docs: DocumentDetail[];
}

export interface DocumentDetail {
  doc_type: DocType;
  doc_id: string;
  shared_with: string | null;    // e.g. YouTube privacy = "google" (same document)
  source_urls: string[];
  coverage_flag: string;
  versions: VersionEntry[];
  changes: ChangeCard[];
}

export interface VersionEntry {
  idx: number;
  date: string;                  // ISO date first seen in the archive
  archive_url: string;
  words: number;
  reading_minutes: number;
  fk_grade: number | null;
  last_updated: string | null;   // date printed in the document, if any
  // diff vs previous version (null for the first version)
  diff: { pct_changed: number; sentences_added: number; sentences_removed: number; sentences_modified: number } | null;
  // LLM version-pair summary (null for first version or before Stage C)
  verdict: Verdict | null;
  headline: string | null;       // "what this update really means for you"
  top_changes: string[];
  n_substantive: number;
}

export interface ChangeCard {
  id: string;                    // stable, used for voting
  version_idx: number;
  date: string;
  category: string;
  impact: Impact;
  severity: 1 | 2 | 3;
  summary: string;
  rationale: string;
  evidence_old: string | null;   // short quotes only (<= 40 words)
  evidence_new: string | null;
  archive_old: string | null;
  archive_new: string | null;
}

export interface VoteCounts {
  worse: number;
  neutral: number;
  better: number;
}

export const CATEGORY_LABELS: Record<string, string> = {
  data_collection: "Data collection",
  data_sharing_third_parties: "Sharing with third parties",
  data_sale_or_advertising: "Data sale & advertising",
  ai_model_training: "AI model training",
  data_retention: "Data retention",
  user_rights_access_deletion_optout: "Your rights (access, delete, opt out)",
  content_license_ip: "License to your content",
  dispute_resolution_arbitration_class_action: "Arbitration & class actions",
  unilateral_changes_notice: "Changes & notice",
  children_minors: "Children & minors",
  location_biometric_sensitive_data: "Location, biometric & sensitive data",
  security_breach: "Security & breaches",
  jurisdiction_law_enforcement: "Jurisdiction & law enforcement",
  account_termination: "Account termination",
  pricing_payment_auto_renewal: "Pricing & auto-renewal",
  other: "Other",
};

/** data/highlights.json : up to ~60 clear, quoted changes for the ticker and the "Spot the catch" game */
export interface Highlight {
  company_id: string;
  company: string;
  doc_type: DocType;
  change: ChangeCard;
}
