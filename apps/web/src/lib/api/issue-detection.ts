import { request } from "./client";
import type {
  IssueDetectionRunPayload,
  IssueDetectionRunResponse,
  IssueDetectionStep,
} from "./types";

export function runIssueDetectionStep(
  step: IssueDetectionStep,
  payload: IssueDetectionRunPayload,
) {
  return request<IssueDetectionRunResponse>(`/issue-detection/${step}/run`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}
