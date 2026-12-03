export type RuleClassification = "pass" | "fail" | "warning" | "insufficient_data" | "not_assessed" | "not_applicable";
export type ReadinessStatus = "ready" | "ready_with_limitations" | "blocked";
export type FactorStatus = "compatible" | "incompatible" | "unknown" | "not_applicable" | "not_assessed";
export type ComparabilityDecision = "comparable" | "conditionally_comparable" | "not_comparable" | "insufficient_information" | "not_assessed";

export interface QAQCRuleSet {
  ruleSetId: string;
  version: string;
  purpose: string;
  source: string;
  rationale: string;
  parameters: Record<string, unknown>;
  published: boolean;
}

export interface QAQCEvaluation {
  evaluationId: string;
  projectId: string;
  observationSetId: string;
  controlId: string;
  ruleSetId: string;
  ruleSetVersion: string;
  result: RuleClassification;
  metrics: Record<string, unknown>;
  warnings: string[];
  missingInformation: string[];
  scientificLimitations: string[];
  impactScope: string;
  impactIds: string[];
  evidenceReferences: string[];
  evaluatedAt: string;
}

export interface MethodComparabilityAssessment {
  assessmentId: string;
  inputObservationSetIds: string[];
  inputMethodContextIds: string[];
  analyte: string;
  ruleSetId: string;
  ruleSetVersion: string;
  decision: ComparabilityDecision;
  factorStatuses: Record<string, FactorStatus>;
  compatibleFactors: string[];
  incompatibleFactors: string[];
  unknownFactors: string[];
  warnings: string[];
  limitations: string[];
  missingInformation: string[];
}

export interface ScientificReadinessResult {
  projectId: string;
  observationSetId: string;
  algorithmId: string;
  status: ReadinessStatus;
  reasons: string[];
  warnings: string[];
  missingInformation: string[];
  scientificLimitations: string[];
  blockingEvaluationIds: string[];
}
