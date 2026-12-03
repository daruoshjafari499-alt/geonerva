// Shared TypeScript types between web and (future) mobile clients.
// Mirrors core entities in docs/DATA_MODEL.md — keep in sync.

export type ProjectStage =
  | "prospect"
  | "reconnaissance"
  | "geological_evidence"
  | "exploration_target"
  | "drill_target"
  | "mineralized_body_model"
  | "resource_definition"
  | "mining_study"
  | "development_decision";

export interface Project {
  id: string;
  organizationId: string;
  jurisdictionId: string | null;
  name: string;
  description: string | null;
  stage: ProjectStage;
  createdAt: string;
  updatedAt: string;
}

export type MaturityLevel = "not_established" | "low" | "medium" | "high";

export interface ProjectMaturityEntry {
  projectId: string;
  domain: string; // e.g. "geology" | "geochemistry" | "geophysics" | "structure" | "drilling" | "model" | "resource"
  maturity: MaturityLevel;
}

export * from "./scientific-analysis";
export * from "./scientific-rules";
export * from "./scientific-execution";
