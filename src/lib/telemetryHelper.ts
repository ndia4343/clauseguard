/**
 * Dynamic Commercial Telemetry & Compliance State Helpers
 * 
 * Computes realistic estimator saved hours based on audited clause count and document volume.
 * Provides unrated neutral status for blank/cleared states to eliminate false alarms.
 */

export interface TelemetryEstimate {
  hoursSavedText: string;
  subtext: string;
  isUnrated: boolean;
}

export interface ComplianceRatingDisplay {
  scoreText: string;
  statusText: string;
  badgeStyle: string;
  isUnrated: boolean;
}

/**
 * Calculates estimator review hours saved dynamically based on:
 * - Number of audited clause findings
 * - Length of analyzed contract text
 * - Cleared / unrated state
 */
export function calculateDynamicHoursSaved(
  findingCount: number,
  docTextLength: number,
  isCleared: boolean
): TelemetryEstimate {
  if (isCleared || (findingCount === 0 && docTextLength === 0)) {
    return {
      hoursSavedText: "—",
      subtext: "Awaiting Document Scan",
      isUnrated: true,
    };
  }

  // Construction commercial standard:
  // - Experienced Quantity Surveyor spends ~12-15 minutes analyzing each flagged commercial clause
  // - ~10 minutes per 1,000 words reading general specifications and preamble
  const wordCount = Math.max(0, Math.round(docTextLength / 6));
  const readingMinutes = (wordCount / 1000) * 10;
  const clauseReviewMinutes = Math.max(1, findingCount) * 14;

  const totalMinutes = readingMinutes + clauseReviewMinutes;
  const rawHours = Math.max(0.5, Math.round((totalMinutes / 60) * 10) / 10);

  return {
    hoursSavedText: `${rawHours.toFixed(1)} hrs`,
    subtext: `${findingCount} provision${findingCount === 1 ? "" : "s"} evaluated`,
    isUnrated: false,
  };
}

/**
 * Formats compliance rating and status text with honest neutral state for empty workspaces.
 */
export function formatHonestComplianceRating(
  score: number,
  isCleared: boolean,
  hasFindingsOrText: boolean
): ComplianceRatingDisplay {
  if (isCleared || !hasFindingsOrText) {
    return {
      scoreText: "— / 100",
      statusText: "Status: Awaiting Document",
      badgeStyle: "text-stone-500",
      isUnrated: true,
    };
  }

  if (score >= 90) {
    return {
      scoreText: `${score}/100`,
      statusText: "Status: Low Commercial Risk",
      badgeStyle: "text-[#2E7D5B]",
      isUnrated: false,
    };
  }

  if (score >= 75) {
    return {
      scoreText: `${score}/100`,
      statusText: "Status: Moderate Commercial Risk",
      badgeStyle: "text-amber-800",
      isUnrated: false,
    };
  }

  return {
    scoreText: `${score}/100`,
    statusText: "Status: High Commercial Risk",
    badgeStyle: "text-[#C83E3B]",
    isUnrated: false,
  };
}
