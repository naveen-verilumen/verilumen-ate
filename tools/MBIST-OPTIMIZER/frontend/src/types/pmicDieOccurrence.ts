export interface LotCount {
  lot: string;
  mbist_fail_count: number;
  share_percent: number;
}

export interface MbistFailureRecord {
  die_id: string;
  lot: string;
  wafer: string;
  site: string;
  x: number | null;
  y: number | null;
  result: string;
  first_fail: string;
  blocks_failed: string;
  mbist_time_ms: string;
  other_failing_blocks: string[];
  failing_memory: string;
  failure_address: string;
  failure_bit: string;
  fault_classification: string;
  memory_level_diagnostic: string;
}

export interface MbistFailureSummary {
  source_file: string;
  source_notice: string;
  mbist_failing_dies: number;
  distinct_lots: number;
  distinct_wafers: number;
  distinct_sites: number;
  identified_failing_memories: number;
}

export interface MbistFailureReport {
  summary: MbistFailureSummary;
  records: MbistFailureRecord[];
  lots: LotCount[];
}
