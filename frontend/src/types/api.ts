export interface SymbolInfo {
  name: string;
  kind: 'class' | 'function' | 'method';
  signature: string;
  docstring: string;
}

export interface ModuleInfo {
  path: string;
  loc: number;
  imports: string[];
  symbols: SymbolInfo[];
  is_test: boolean;
  is_entry_point: boolean;
}

export interface RepoIntelligenceReport {
  repo_name: string;
  baseline_commit_sha: string;
  branch: string;
  primary_language: string;
  framework: string;
  architecture_summary: string;
  directory_tree: string[];
  entry_points: string[];
  dependencies: string[];
  modules: ModuleInfo[];
  existing_tests: string[];
  existing_test_functions: number;
  readme_verification: {
    readme_present: boolean;
    documented_features: string[];
    verified_against_code: string[];
    discrepancies: string[];
  };
  baseline_health: Record<string, unknown>;
  task_opportunities: string[];
}

export interface SnapshotSummary {
  id: string;
  branch: string;
  commit_sha: string;
  file_count: number;
  existing_test_count: number;
  baseline_tests_passed: boolean | null;
  test_coverage_estimate: number | null;
  intelligence_report: RepoIntelligenceReport;
  created_at: string;
}

export interface RepositoryItem {
  id: string;
  team_id: string;
  name: string;
  source_type: string;
  source_url: string | null;
  default_branch: string;
  target_language: string;
  detected_language: string | null;
  detected_framework: string | null;
  status: string;
  error_message: string | null;
  created_at: string;
  updated_at: string;
  latest_snapshot: SnapshotSummary | null;
}

export interface AcceptanceCriterion {
  id: string;
  criterion_code: string;
  description: string;
  verification_type: string;
  mapped_tests: string[];
}

export interface ReferenceImplementation {
  id: string;
  baseline_commit_sha: string;
  patch_diff: string;
  modified_files: string[];
  explanation: string;
  execution_logs: string;
  status: string;
  generation_mode: string;
  created_at: string;
}

export interface TestCaseDescription {
  test_name: string;
  category: string;
  criterion_codes: string[];
  description: string;
  expected_outcome: string;
}

export interface TestSuite {
  id: string;
  blinded_from_implementation: boolean;
  test_files: Record<string, string>;
  test_case_descriptions: TestCaseDescription[];
  requirement_to_test_map: Record<string, string[]>;
  expected_outcomes: Record<string, string>;
  coverage_report: Record<string, unknown>;
  total_tests: number;
  generation_mode: string;
  created_at: string;
}

export interface TestExecution {
  id: string;
  phase: string;
  command: string;
  sandbox_backend: string;
  is_fully_isolated: boolean;
  exit_code: number;
  passed_count: number;
  failed_count: number;
  error_count: number;
  stdout: string;
  stderr: string;
  duration_ms: number;
  timed_out: boolean;
  executed_at: string;
}

export interface ValidationReport {
  id: string;
  baseline_reproducible: boolean;
  baseline_tests_failed_as_expected: boolean;
  patch_applied_cleanly: boolean;
  feature_tests_passed: boolean;
  regression_tests_passed: boolean;
  static_analysis_passed: boolean;
  mutation_check_passed: boolean;
  is_fully_isolated: boolean;
  sandbox_backend: string;
  overall_passed: boolean;
  failure_reasons: string[];
  static_analysis_findings: Array<{ file: string; line: number; severity: string; message: string }>;
  evidence: Record<string, unknown>;
  created_at: string;
}

export interface QualityScore {
  id: string;
  policy_version: string;
  requirement_clarity: number;
  solvability: number;
  testability: number;
  test_quality: number;
  regression_safety: number;
  diversity: number;
  reproducibility: number;
  overall_score: number;
  mandatory_gate_passed: boolean;
  mandatory_override_reasons: string[];
  dimension_explanations: Record<string, string>;
  verdict: string;
  created_at: string;
}

export interface ArtifactInfo {
  id: string;
  package_name: string;
  sha256: string;
  size_bytes: number;
  manifest: string[];
  created_at: string;
}

export interface TaskSummary {
  id: string;
  task_code: string;
  team_id: string;
  repository_id: string;
  repository_name: string;
  snapshot_id: string;
  workflow_id: string | null;
  baseline_commit_sha: string;
  title: string;
  category: string;
  complexity: 'low' | 'medium' | 'high';
  status: string;
  generation_mode: string;
  diversity_score: number | null;
  max_similarity: number | null;
  rejection_reason: string | null;
  overall_quality_score: number | null;
  validation_passed: boolean | null;
  is_fully_isolated: boolean | null;
  sandbox_backend: string | null;
  has_package: boolean;
  package_name: string | null;
  created_at: string;
  updated_at: string;
}

export interface TaskDetail extends TaskSummary {
  business_scenario: string;
  problem_statement: string;
  functional_requirements: string[];
  non_functional_requirements: string[];
  expected_io_behavior: Record<string, unknown>;
  edge_cases: string[];
  technical_constraints: string[];
  relevant_modules: string[];
  diversity_feedback: Record<string, unknown>;
  acceptance_criteria: AcceptanceCriterion[];
  reference_implementation: ReferenceImplementation | null;
  test_suite: TestSuite | null;
  test_executions: TestExecution[];
  validation_report: ValidationReport | null;
  quality_score: QualityScore | null;
  artifact: ArtifactInfo | null;
}

export interface AgentExecutionItem {
  id: string;
  task_id: string | null;
  agent_name: string;
  step_name: string;
  status: string;
  attempt: number;
  max_attempts: number;
  generation_mode: string;
  prompt_version: string;
  input_summary: Record<string, unknown>;
  output_summary: Record<string, unknown>;
  error_category: string | null;
  error_message: string | null;
  started_at: string;
  completed_at: string | null;
  duration_ms: number | null;
}

export interface WorkflowItem {
  id: string;
  team_id: string;
  correlation_id: string;
  repository_id: string;
  repository_name: string;
  snapshot_id: string | null;
  status: string;
  current_step: string;
  generation_mode: string;
  execution_backend: string;
  config: Record<string, unknown>;
  summary: Record<string, unknown>;
  error_message: string | null;
  started_at: string;
  completed_at: string | null;
  duration_ms: number | null;
  agent_executions: AgentExecutionItem[];
}

export interface AuditEventItem {
  id: string;
  event_type: string;
  actor: string;
  severity: string;
  message: string;
  payload: Record<string, unknown>;
  created_at: string;
}

export interface AnalyticsOverview {
  kpis: {
    total_repositories: number;
    analyzed_repositories: number;
    total_tasks_generated: number;
    tasks_approved: number;
    tasks_rejected: number;
    validation_success_rate: number;
    average_quality_score: number;
    average_generation_time_ms: number;
    test_executions_count: number;
    feature_and_regression_tests_passed: number;
    feature_and_regression_tests_failed: number;
    duplicates_detected: number;
  };
  validation_breakdown: { passed: number; failed: number };
  quality_distribution: Array<{ bucket: string; count: number }>;
  complexity_distribution: Array<{ complexity: string; count: number }>;
  category_distribution: Array<{ category: string; count: number }>;
  status_distribution: Array<{ status: string; count: number }>;
  average_dimension_scores: Record<string, number>;
  agent_performance: Array<{
    agent_name: string;
    runs: number;
    succeeded: number;
    failed: number;
    success_rate: number;
    avg_duration_ms: number;
    retries: number;
  }>;
}

export interface SystemConfig {
  app_name: string;
  app_env: string;
  llm: {
    provider: string;
    model: string;
    has_api_key: boolean;
    is_local_dev_mode: boolean;
  };
  sandbox: {
    configured_backend: string;
    effective_backend: string;
    docker_daemon_available: boolean;
    is_fully_isolated: boolean;
    docker_image: string;
    cpu_limit: string;
    memory_limit: string;
    pids_limit: number;
    timeout_seconds: number;
    network_disabled: boolean;
  };
  scoring_policy: {
    weight_requirement_clarity: number;
    weight_solvability: number;
    weight_testability: number;
    weight_test_quality: number;
    weight_regression_safety: number;
    weight_diversity: number;
    weight_reproducibility: number;
    min_overall_score: number;
    min_clarity_score: number;
    min_diversity_score: number;
    max_duplicate_similarity: number;
    policy_version: string;
  };
  security_limitations: string[];
}
