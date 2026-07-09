import type { AuthUser } from "../../../lib/api";
import UserManagementPageComponent from "../components/UserManagementPage";

type UserManagementPageProps = {
  currentUser: AuthUser;
  users: AuthUser[];
  onRefreshUsers: () => Promise<void>;
};

export default function UserManagementPage(props: UserManagementPageProps) {
  return <UserManagementPageComponent {...props} />;
}
