import { Alert, Center, Loader } from "@mantine/core";
import { Navigate, Outlet, useLocation } from "react-router-dom";
import { useMe, type UserRole } from "./useAuth";

export function RequireAuth() {
  const me = useMe();
  const location = useLocation();

  if (me.isPending) {
    return (
      <Center h="100vh">
        <Loader />
      </Center>
    );
  }

  if (!me.data) {
    return <Navigate to="/login" state={{ from: location.pathname + location.search }} replace />;
  }

  return <Outlet />;
}

export function RequireRole({ role }: { role: UserRole }) {
  const me = useMe();

  if (me.isPending) {
    return (
      <Center py="xl">
        <Loader size="sm" />
      </Center>
    );
  }

  if (!me.data || me.data.role !== role) {
    return (
      <Alert color="red" title="Access restricted">
        Only librarians can view this page.
      </Alert>
    );
  }

  return <Outlet />;
}
