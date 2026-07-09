import type {
  ExtractionConfig,
  ExtractionMode,
  SocialAccount,
  SocialTargetAccount,
} from "../../../lib/api";

type UsePlatformLabOptions = {
  accounts: SocialAccount[];
  extractionConfigs: ExtractionConfig[];
  targets: SocialTargetAccount[];
  selectedAccountId: string;
  selectedTargetId: string;
  selectedExtractionConfigId: string;
  extractionMode: ExtractionMode;
};

export function usePlatformLab({
  accounts,
  extractionConfigs,
  targets,
  selectedAccountId,
  selectedTargetId,
  selectedExtractionConfigId,
  extractionMode,
}: UsePlatformLabOptions) {
  const validAccounts = accounts.filter((account) => account.session_status === "VALID");
  const selectedAccount = accounts.find((item) => item.id === selectedAccountId) || null;
  const selectedTarget = targets.find((item) => String(item.id) === selectedTargetId) || null;
  const filteredExtractionConfigs = extractionConfigs.filter(
    (config) => config.extraction_mode === extractionMode,
  );
  const selectedExtractionConfig =
    filteredExtractionConfigs.find((config) => config.id === selectedExtractionConfigId) || null;

  return {
    filteredExtractionConfigs,
    isSavedConfigSelected: Boolean(selectedExtractionConfig),
    selectedAccount,
    selectedExtractionConfig,
    selectedTarget,
    validAccounts,
  };
}
