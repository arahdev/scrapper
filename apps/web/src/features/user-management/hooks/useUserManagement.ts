import { useEffect, useState } from "react";

import { listUsers, type AuthUser } from "../../../lib/api";

export function useUserManagement() {
  const [users, setUsers] = useState<AuthUser[]>([]);
  const [usersError, setUsersError] = useState<string | null>(null);

  async function loadUsers() {
    try {
      const usersResponse = await listUsers();
      setUsers(usersResponse.items);
      setUsersError(null);
    } catch (loadError) {
      setUsersError(loadError instanceof Error ? loadError.message : String(loadError));
      throw loadError;
    }
  }

  useEffect(() => {
    void loadUsers().catch(() => {});
  }, []);

  return {
    loadUsers,
    users,
    usersError,
  };
}
