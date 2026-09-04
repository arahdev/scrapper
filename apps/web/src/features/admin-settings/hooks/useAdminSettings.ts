import { useEffect, useState } from "react";

import {
  getAdminSettings,
  updateContentMaturitySettings,
  type AdminSettings,
} from "../../../lib/api";

export function useAdminSettings() {
  const [adminSettings, setAdminSettings] = useState<AdminSettings | null>(null);
  const [adminSettingsError, setAdminSettingsError] = useState<string | null>(null);
  const [isLoadingAdminSettings, setIsLoadingAdminSettings] = useState(false);
  const [isUpdatingAdminSettings, setIsUpdatingAdminSettings] = useState(false);

  async function loadAdminSettings() {
    setIsLoadingAdminSettings(true);
    try {
      const response = await getAdminSettings();
      setAdminSettings(response);
      setAdminSettingsError(null);
    } catch (loadError) {
      setAdminSettingsError(loadError instanceof Error ? loadError.message : String(loadError));
      throw loadError;
    } finally {
      setIsLoadingAdminSettings(false);
    }
  }

  async function updateContentMatureHours(contentMatureHours: number) {
    setIsUpdatingAdminSettings(true);
    try {
      const response = await updateContentMaturitySettings({
        content_mature_hours: contentMatureHours,
      });
      setAdminSettings(response);
      setAdminSettingsError(null);
      return response;
    } catch (updateError) {
      setAdminSettingsError(updateError instanceof Error ? updateError.message : String(updateError));
      throw updateError;
    } finally {
      setIsUpdatingAdminSettings(false);
    }
  }

  useEffect(() => {
    void loadAdminSettings().catch(() => {});
  }, []);

  return {
    adminSettings,
    adminSettingsError,
    isLoadingAdminSettings,
    isUpdatingAdminSettings,
    loadAdminSettings,
    updateContentMatureHours,
  };
}
