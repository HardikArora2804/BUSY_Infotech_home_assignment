import { AppShell, Badge, Button, Group, NavLink, Stack, Text, Title } from "@mantine/core";
import { Link, Outlet, useLocation, useNavigate } from "react-router-dom";
import { useLogout, useMe } from "../auth/useAuth";

export function AppLayout() {
  const location = useLocation();
  const navigate = useNavigate();
  const { data: user } = useMe();
  const logout = useLogout();

  const isLibrarian = user?.role === "librarian";

  const handleLogout = () => {
    logout.mutate(undefined, {
      onSuccess: () => navigate("/login", { replace: true }),
    });
  };

  return (
    <AppShell
      header={{ height: 56 }}
      navbar={{ width: 240, breakpoint: "sm" }}
      padding="md"
    >
      <AppShell.Header>
        <Group h="100%" px="md" justify="space-between">
          <Title order={4}>Asset Lending</Title>
          {user && (
            <Group gap="sm">
              <Text size="sm" fw={500}>
                {user.name}
              </Text>
              <Badge color={isLibrarian ? "blue" : "teal"} variant="light">
                {user.role}
              </Badge>
              <Button
                variant="subtle"
                size="xs"
                onClick={handleLogout}
                loading={logout.isPending}
              >
                Sign out
              </Button>
            </Group>
          )}
        </Group>
      </AppShell.Header>

      <AppShell.Navbar p="sm">
        <Stack gap={4}>
          <NavLink
            component={Link}
            to="/"
            label="Dashboard"
            active={location.pathname === "/"}
          />
          <NavLink
            component={Link}
            to="/items"
            label="Catalogue"
            active={location.pathname.startsWith("/items")}
          />
          <NavLink
            component={Link}
            to="/loans"
            label={isLibrarian ? "All loans" : "My loans"}
            active={location.pathname.startsWith("/loans")}
          />

          {isLibrarian && (
            <>
              <NavLink
                component={Link}
                to="/custodian-items"
                label="My custodian items"
                active={location.pathname === "/custodian-items"}
              />
              <NavLink
                component={Link}
                to="/alerts"
                label="Overdue alerts"
                active={location.pathname === "/alerts"}
              />
              <NavLink
                component={Link}
                to="/import"
                label="Import CSV"
                active={location.pathname === "/import"}
              />
            </>
          )}
        </Stack>
      </AppShell.Navbar>

      <AppShell.Main>
        <Outlet />
      </AppShell.Main>
    </AppShell>
  );
}
