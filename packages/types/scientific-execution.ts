export type ScientificExecutionStatus =
  | "created"
  | "validating"
  | "requested"
  | "validated"
  | "running"
  | "completed"
  | "completed_with_warnings"
  | "partial"
  | "blocked"
  | "failed"
  | "cancelled";

export type ExecutionStageStatus =
  | "pending"
  | "running"
  | "completed"
  | "completed_with_warnings"
  | "blocked"
  | "failed"
  | "skipped";

export interface ExecutionStageTrace {
  stageName: string;
  status: ExecutionStageStatus;
  inputReferences: string[];
  outputReferences: string[];
  ruleVersions: string[];
  algorithmVersion: string | null;
  warnings: string[];
  limitations: string[];
  failureReason: string | null;
  startedAt: string | null;
  completedAt: string | null;
  provenance: Record<string, unknown>;
}

export interface ScientificExecutionContext {
  contextId: string;
  executionId: string;
  projectId: string;
  requestId: string;
  inputManifest: InputManifestReference;
  algorithmId: string;
  algorithmVersion: string;
  qaqcRuleSetVersions: string[];
  comparabilityRuleSetVersion: string | null;
  readinessPolicyVersion: string;
  parameterHash: string;
  inputSnapshotHash: string;
  executionConfigurationHash: string;
  outputHash: string | null;
  executionStatus: ScientificExecutionStatus;
  trace: ExecutionStageTrace[];
  warnings: string[];
  limitations: string[];
}

export interface InputManifestReference {
  manifestVersion: string;
  observationSetId: string;
  observationSetVersion: number;
  inputSchemaVersion: string;
  parameterHash: string;
  inputSnapshotHash: string;
  hashSchemaVersion: string;
}

export type ScientificEvidenceRelation = "SUPPORTS" | "CONTRADICTS" | "INFORMS" | "DERIVED_FROM";

export interface ScientificEvidenceReference {
  referenceId: string;
  projectId: string;
  evidenceId: string;
  evidenceVersion: number;
  targetType: string;
  targetId: string;
  relation: ScientificEvidenceRelation;
  reason: string;
  provenance: Record<string, unknown>;
  createdAt: string;
  actorReference: string | null;
}

export type ScientificReviewDecision = "ACCEPT" | "REJECT" | "REQUEST_REVISION" | "NEEDS_MORE_DATA";

export interface ScientificReviewEvent {
  reviewEventId: string;
  projectId: string;
  targetType: string;
  targetId: string;
  targetVersion: number;
  decision: ScientificReviewDecision;
  reason: string;
  reviewerReference: string;
  reviewTimestamp: string;
  evidenceReferences: string[];
  supersedesReviewEventId: string | null;
}
