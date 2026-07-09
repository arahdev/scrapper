import type { AuthUser } from "../../../lib/api";
import UserManagementPageComponent from "../components/UserManagementPage";

export type UserManagementPageProps = {
  currentUser: AuthUser;
  users: AuthUser[];
  onRefreshUsers: () => Promise<void>;
};

export default function UserManagementPage(props: UserManagementPageProps) {
  return <UserManagementPageComponent {...props} />;
}
