import { AppShell, Group, NavLink, Text, Title } from "@mantine/core";
import { Link, Outlet, useLocation } from "react-router-dom";

export function AppLayout() {
  const location = useLocation();

  return (
    <AppShell
      header={{ height: 56 }}
      navbar={{ width: 220, breakpoint: "sm" }}
      padding="md"
    >
      <AppShell.Header>
        <Group h="100%" px="md" justify="space-between">
          <Title order={4}>Asset Lending</Title>
          <Text size="sm" c="dimmed">
            Equipment Library
          </Text>
        </Group>
      </AppShell.Header>

      <AppShell.Navbar p="sm">
        <NavLink
          component={Link}
          to="/"
          label="Home"
          active={location.pathname === "/"}
        />
        <NavLink
          component={Link}
          to="/login"
          label="Sign in"
          active={location.pathname === "/login"}
        />
      </AppShell.Navbar>

      <AppShell.Main>
        <Outlet />
      </AppShell.Main>
    </AppShell>
  );
}
