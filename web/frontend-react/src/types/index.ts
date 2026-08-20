export type Role = "admin" | "analyst" | "reviewer" | "client";

export interface User {
  username: string;
  display_name: string;
  role: Role;
  is_staff: boolean;
}

export interface Job {
  id: string;
  project_id?: string;
  project_code?: string;
  project_name?: string;
  patient_name?: string;
  revision: number;
  status: string;
  status_label: string;
  progress_step: string;
  progress_percent: number;
  message: string;
  parameters: Record<string, unknown>;
  config_snapshot: string;
  config_sha256: string;
  pipeline_version: string;
  resume_from_step: string;
  rerun_of: string | null;
  started_at: string | null;
  finished_at: string | null;
  updated_at: string;
  target_node: string;
  node: string;
}

export interface Project {
  id: string;
  code: string;
  name: string;
  patient_name: string;
  patient_no: string;
  status: string;
  status_label: string;
  origin: "local" | "cloud";
  sync_status: string;
  revision: number;
  updated_at: string;
  job: Job | null;
}

export interface Artifact {
  id: string;
  kind: string;
  label: string;
  size: number;
  sha256?: string;
  revision?: number;
  pair_id: string;
  sample_id: string;
  filename?: string;
  storage_scope?: "portal" | "node_local";
  source_path?: string;
  metadata_only?: boolean;
  can_view?: boolean;
  can_download?: boolean;
}

export interface Variant {
  id: number;
  pair_id: string;
  tumor_sample: string;
  normal_sample: string;
  chrom: string;
  pos: number;
  ref: string;
  alt: string;
  gene: string;
  variant_type: string;
  transcript: string;
  exon: string;
  consequence: string;
  hgvsc: string;
  hgvsp: string;
  tumor_dp: number | null;
  tumor_alt_reads: number | null;
  tumor_af: number | null;
  normal_dp: number | null;
  normal_alt_reads: number | null;
  normal_af: number | null;
  tlod: number | null;
  population_af: number | null;
  clinical_summary: string;
  module_source: string;
  review_status: string;
  review_note: string;
}
