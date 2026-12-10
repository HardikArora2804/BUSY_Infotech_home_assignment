import {
  Anchor,
  Badge,
  Box,
  Card,
  Center,
  Group,
  Loader,
  Progress,
  SimpleGrid,
  Stack,
  Table,
  Text,
  Title,
} from "@mantine/core";
import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { apiClient } from "../api/client";
import { extractErrorMessage, useMe } from "../auth/useAuth";
import { LoanStatusBadge, type EffectiveLoanStatus } from "../components/StatusBadges";

const STATUS_COLORS: Record<EffectiveLoanStatus, string> = {
  requested: "yellow",
  issued: "blue",
  overdue: "red",
  returned: "green",
  lost: "dark",
  cancelled: "gray",
};

function formatWeekLabel(isoDate: string): string {
  const parts = isoDate.split("-");
  if (parts.length !== 3) return isoDate;
  const dt = new Date(Number(parts[0]), Number(parts[1]) - 1, Number(parts[2]));
  return dt.toLocaleDateString(undefined, { month: "short", day: "numeric" });
}

export function HomePage() {
  const { data: user } = useMe();

  const healthQuery = useQuery({
    queryKey: ["healthz"],
    queryFn: async () => {
      const { data, error } = await apiClient.GET("/api/healthz");
      if (error || !data) {
        throw new Error("Health check failed");
      }
      return data;
    },
  });

  const dashboardQuery = useQuery({
    queryKey: ["dashboard"],
    queryFn: async () => {
      const { data, error } = await apiClient.GET("/api/dashboard");
      if (error || !data) {
        throw new Error(extractErrorMessage(error, "Failed to load dashboard"));
      }
      return data;
    },
  });

  const dash = dashboardQuery.data;
  const totalLoans = dash
    ? dash.status_breakdown.reduce((acc, item) => acc + item.count, 0)
    : 0;
  const maxWeeklyReturns = dash?.returns_by_week
    ? Math.max(1, ...dash.returns_by_week.map((pt) => pt.returned_count))
    : 1;

  return (
    <Stack gap="md">
      <Group justify="space-between" align="center" wrap="wrap">
        <div>
          <Title order={2}>Dashboard</Title>
          <Text size="sm" c="dimmed">
            Welcome, {user?.name} ({user?.email}, {user?.role}).
          </Text>
        </div>
        <Group gap="xs">
          <Badge color={healthQuery.isSuccess ? "green" : "gray"} variant="light">
            {healthQuery.data ? `API status: ${healthQuery.data.status}` : "API checking..."}
          </Badge>
          {user?.role === "librarian" && (
            <Badge color="blue" variant="light">
              Librarian overview
            </Badge>
          )}
        </Group>
      </Group>

      {dashboardQuery.isLoading ? (
        <Center py="xl">
          <Loader size="sm" />
        </Center>
      ) : dashboardQuery.isError || !dash ? (
        <Card withBorder radius="md" p="md">
          <Text c="red" size="sm">
            {(dashboardQuery.error as Error | null)?.message ?? "Unable to load dashboard."}
          </Text>
        </Card>
      ) : (
        <>
          <SimpleGrid cols={{ base: 1, sm: 2, lg: 4 }} spacing="md">
            <Card withBorder radius="md" p="md">
              <Text size="xs" tt="uppercase" fw={700} c="dimmed">
                Items currently out
              </Text>
              <Title order={1} mt={4} c="blue">
                {dash.items_out}
              </Title>
              <Anchor component={Link} to="/loans?status=issued" size="xs">
                Includes overdue loans →
              </Anchor>
            </Card>

            <Card withBorder radius="md" p="md">
              <Text size="xs" tt="uppercase" fw={700} c="dimmed">
                Overdue loans
              </Text>
              <Title order={1} mt={4} c={dash.items_overdue > 0 ? "red" : undefined}>
                {dash.items_overdue}
              </Title>
              <Anchor component={Link} to="/loans?status=overdue" size="xs">
                View overdue loans →
              </Anchor>
            </Card>

            <Card withBorder radius="md" p="md">
              <Text size="xs" tt="uppercase" fw={700} c="dimmed">
                Returned this week
              </Text>
              <Title order={1} mt={4} c="teal">
                {dash.returned_this_week}
              </Title>
              <Anchor component={Link} to="/loans?status=returned" size="xs">
                Since Monday 00:00 →
              </Anchor>
            </Card>

            <Card withBorder radius="md" p="md">
              <Text size="xs" tt="uppercase" fw={700} c="dimmed">
                Active catalogue items
              </Text>
              <Title order={1} mt={4}>
                {dash.total_items}
              </Title>
              <Text size="xs" c="dimmed">
                {dash.archived_items} archived item(s) excluded
              </Text>
            </Card>
          </SimpleGrid>

          <SimpleGrid cols={{ base: 1, md: dash.returns_by_week ? 2 : 1 }} spacing="md">
            <Card withBorder radius="md" p="md">
              <Group justify="space-between" mb="sm">
                <Title order={4}>Loans by status</Title>
                <Text size="xs" c="dimmed">
                  {totalLoans} total
                </Text>
              </Group>
              <Stack gap="xs">
                {dash.status_breakdown.map((entry) => {
                  const pct = totalLoans > 0 ? (entry.count / totalLoans) * 100 : 0;
                  return (
                    <Stack key={entry.status} gap={4}>
                      <Group justify="space-between">
                        <Group gap="xs">
                          {entry.status === "issued" ? (
                            <>
                              <LoanStatusBadge status={entry.status} />
                              <Text size="xs" c="dimmed">
                                (on time)
                              </Text>
                            </>
                          ) : (
                            <Anchor component={Link} to={`/loans?status=${entry.status}`} size="sm">
                              <LoanStatusBadge status={entry.status} />
                            </Anchor>
                          )}
                        </Group>
                        <Text size="sm" fw={600}>
                          {entry.count}
                        </Text>
                      </Group>
                      <Progress value={pct} color={STATUS_COLORS[entry.status]} size="sm" />
                    </Stack>
                  );
                })}
              </Stack>
            </Card>

            {dash.returns_by_week && (
              <Card withBorder radius="md" p="md">
                <Group justify="space-between" mb="sm">
                  <Title order={4}>Returns per week (last 8 weeks)</Title>
                  <Text size="xs" c="dimmed">
                    Week starting Monday
                  </Text>
                </Group>
                <Group align="flex-end" justify="space-between" gap="xs" pt="md">
                  {dash.returns_by_week.map((pt) => {
                    const barHeightPx =
                      pt.returned_count === 0
                        ? 4
                        : Math.max(8, Math.round((pt.returned_count / maxWeeklyReturns) * 120));
                    return (
                      <Stack key={pt.week_start} align="center" gap={6} style={{ flex: 1 }}>
                        <Text size="xs" fw={600}>
                          {pt.returned_count}
                        </Text>
                        <Box
                          h={120}
                          w="100%"
                          style={{
                            display: "flex",
                            alignItems: "flex-end",
                            justifyContent: "center",
                          }}
                        >
                          <Box
                            w="75%"
                            style={{
                              height: `${barHeightPx}px`,
                              backgroundColor:
                                pt.returned_count > 0
                                  ? "var(--mantine-color-teal-6)"
                                  : "var(--mantine-color-gray-3)",
                              borderRadius: "4px 4px 0 0",
                            }}
                            title={`${pt.week_start}: ${pt.returned_count} returned`}
                          />
                        </Box>
                        <Text size="xs" c="dimmed" ta="center" lh={1.1}>
                          {formatWeekLabel(pt.week_start)}
                        </Text>
                      </Stack>
                    );
                  })}
                </Group>
              </Card>
            )}
          </SimpleGrid>

          {dash.custodian_breakdown && (
            <Card withBorder radius="md" p="md">
              <Group justify="space-between" mb="xs" wrap="wrap">
                <Title order={4}>Loans by custodian</Title>
                <Text size="xs" c="dimmed">
                  Items with two custodians are counted under each custodian.
                </Text>
              </Group>
              <Table.ScrollContainer minWidth={640}>
                <Table striped highlightOnHover>
                  <Table.Thead>
                    <Table.Tr>
                      <Table.Th>Custodian</Table.Th>
                      <Table.Th>Requested</Table.Th>
                      <Table.Th>Issued</Table.Th>
                      <Table.Th>Overdue</Table.Th>
                      <Table.Th>Returned</Table.Th>
                      <Table.Th>Lost</Table.Th>
                      <Table.Th>Cancelled</Table.Th>
                      <Table.Th>Total</Table.Th>
                    </Table.Tr>
                  </Table.Thead>
                  <Table.Tbody>
                    {dash.custodian_breakdown.map((row) => (
                      <Table.Tr key={row.librarian_id ?? "unassigned"}>
                        <Table.Td fw={500}>{row.librarian_name}</Table.Td>
                        <Table.Td>{row.requested}</Table.Td>
                        <Table.Td>{row.issued}</Table.Td>
                        <Table.Td c={row.overdue > 0 ? "red" : undefined} fw={row.overdue > 0 ? 600 : undefined}>
                          {row.overdue}
                        </Table.Td>
                        <Table.Td>{row.returned}</Table.Td>
                        <Table.Td>{row.lost}</Table.Td>
                        <Table.Td>{row.cancelled}</Table.Td>
                        <Table.Td fw={600}>{row.total}</Table.Td>
                      </Table.Tr>
                    ))}
                  </Table.Tbody>
                </Table>
              </Table.ScrollContainer>
            </Card>
          )}
        </>
      )}
    </Stack>
  );
}
