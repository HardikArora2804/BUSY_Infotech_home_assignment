import { AppShell, Badge, Burger, Button, Group, NavLink, Stack, Text, Title } from "@mantine/core";
import { useDisclosure } from "@mantine/hooks";
import { useQuery } from "@tanstack/react-query";
import { Link, Outlet, useLocation, useNavigate } from "react-router-dom";
import { apiClient } from "../api/client";
import { useLogout, useMe } from "../auth/useAuth";

export function AppLayout() {
  const location = useLocation();
  const navigate = useNavigate();
  const { data: user } = useMe();
  const logout = useLogout();
  const [mobileOpened, { toggle, close }] = useDisclosure(false);

  const isLibrarian = user?.role === "librarian";

  const alertCountQuery = useQuery({
    queryKey: ["alerts-count"],
    enabled: isLibrarian,
    refetchInterval: 60_000,
    refetchOnWindowFocus: true,
    queryFn: async () => {
      const { data, error } = await apiClient.GET("/api/alerts/count");
      if (error || !data) {
        return { count: 0 };
      }
      return data;
    },
  });
  const alertCount = alertCountQuery.data?.count ?? 0;

  const handleLogout = () => {
    close();
    navigate("/login", { replace: true, state: { signedOut: true } });
    logout.mutate();
  };

  return (
    <AppShell
      header={{ height: 56 }}
      navbar={{ width: 240, breakpoint: "sm", collapsed: { mobile: !mobileOpened } }}
      padding="md"
    >
      <AppShell.Header>
        <Group h="100%" px="md" justify="space-between" wrap="nowrap">
          <Group gap="sm" wrap="nowrap">
            <Burger
              opened={mobileOpened}
              onClick={toggle}
              hiddenFrom="sm"
              size="sm"
              aria-label="Toggle navigation"
            />
            <Title order={4} style={{ whiteSpace: "nowrap" }}>
              Asset Lending
            </Title>
          </Group>
          {user && (
            <Group gap="xs" wrap="nowrap">
              <Text size="sm" fw={500} visibleFrom="xs" truncate>
                {user.name}
              </Text>
              <Badge color={isLibrarian ? "blue" : "teal"} variant="light" visibleFrom="sm">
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
            onClick={close}
          />
          <NavLink
            component={Link}
            to="/items"
            label="Catalogue"
            active={location.pathname.startsWith("/items")}
            onClick={close}
          />
          <NavLink
            component={Link}
            to="/loans"
            label={isLibrarian ? "All loans" : "My loans"}
            active={location.pathname.startsWith("/loans")}
            onClick={close}
          />

          {isLibrarian && (
            <>
              <NavLink
                component={Link}
                to="/custodian-items"
                label="My custodian items"
                active={location.pathname === "/custodian-items"}
                onClick={close}
              />
              <NavLink
                component={Link}
                to="/alerts"
                label="Overdue alerts"
                active={location.pathname === "/alerts"}
                onClick={close}
                rightSection={
                  alertCount > 0 ? (
                    <Badge size="xs" color="red" variant="filled">
                      {alertCount}
                    </Badge>
                  ) : null
                }
              />
              <NavLink
                component={Link}
                to="/import"
                label="Import CSV"
                active={location.pathname === "/import"}
                onClick={close}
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
