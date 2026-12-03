export type ObservationStatus = "recorded" | "validated" | "usable" | "limited" | "rejected" | "not_assessed";
export type LaboratoryResultStatus = "reported" | "below_detection" | "above_quantification" | "missing" | "not_reported" | "invalid" | "qualified";
export type InterpretationReadiness = "not_assessed" | "ready" | "limited" | "human_review_required" | "blocked";
export type ComparabilityDecision = "not_assessed" | "comparable" | "conditionally_comparable" | "not_comparable";

export interface ObservationSet {
  observationSetId: string;
  projectId: string;
  datasetId: string;
  canonicalMaterializationRunId: string;
  setKind: string;
  status: string;
  methodContextId: string | null;
  version: number;
  supersedesSetId: string | null;
  synthetic: boolean;
}

export interface LaboratoryObservation {
  observationId: string;
  observationSetId: string;
  projectId: string;
  canonicalSampleId: string;
  canonicalAssayResultId: string;
  observationStatus: ObservationStatus;
  laboratoryResultStatus: LaboratoryResultStatus;
  interpretationReadiness: InterpretationReadiness;
  methodContextId: string | null;
  methodComparability: ComparabilityDecision;
  limitations: string[];
  provenance: Record<string, unknown>;
  version: number;
  supersedesObservationId: string | null;
}

export interface CanonicalAssayProjection {
  canonicalAssayResultId: string;
  analyte: string;
  valueRaw: string;
  valueNumeric: number | null;
  unit: string | null;
  qualifier: string | null;
}

export interface InputManifest {
  observationSetId: string;
  observationSetVersion: number;
  canonicalAssays: Array<{ id: string; version: number }>;
  laboratoryObservations: Array<{ id: string; version: number }>;
  methodContextIds: string[];
  qaqcEvaluationIds: string[];
  comparabilityRuleSetVersion: string;
  inputSchemaVersion: string;
  parameterHash: string;
  inputSnapshotHash: string;
  hashSchemaVersion?: string;
  qaqcRuleSetVersions?: string[];
  readinessPolicyVersion?: string | null;
  unitRuleVersions?: string[];
}

export interface AnalysisRequest {
  interfaceName: "geonerva.scientific-analysis";
  interfaceVersion: string;
  requestId: string;
  projectId: string;
  purpose: string;
  observationSetId: string;
  algorithmId: string;
  algorithmVersion: string;
  inputSchemaId: string;
  inputSchemaVersion: string;
  inputManifest: InputManifest;
  parameters: Record<string, unknown>;
  prerequisites: string[];
  requestedBy: string;
}

export interface AnalysisResult {
  interfaceName: "geonerva.scientific-analysis";
  interfaceVersion: string;
  requestId: string;
  resultId: string;
  executionId: string;
  algorithmId: string;
  algorithmVersion: string;
  outputSchemaId: string;
  outputSchemaVersion: string;
  status: "completed" | "partial" | "failed";
  output: Record<string, unknown>;
  warnings: string[];
  limitations: string[];
  provenance: Record<string, unknown>;
  humanReviewRequired: boolean;
  reviewStatus: "unreviewed" | "accepted" | "rejected" | "revision_requested";
  outputHash: string;
  scientificStatus: "ready" | "ready_with_limitations";
}
