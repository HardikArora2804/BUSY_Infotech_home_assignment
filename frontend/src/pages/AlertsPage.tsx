import {
  Anchor,
  Badge,
  Button,
  Card,
  Center,
  Group,
  Loader,
  Stack,
  Table,
  Text,
  Title,
} from "@mantine/core";
import { notifications } from "@mantine/notifications";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { apiClient } from "../api/client";
import { extractErrorMessage } from "../auth/useAuth";
import { formatDateTime } from "../components/StatusBadges";

export function AlertsPage() {
  const queryClient = useQueryClient();

  const alertsQuery = useQuery({
    queryKey: ["alerts"],
    queryFn: async () => {
      const { data, error } = await apiClient.GET("/api/alerts");
      if (error || !data) {
        throw new Error(extractErrorMessage(error, "Failed to load overdue alerts"));
      }
      return data;
    },
  });

  const dismissMutation = useMutation({
    mutationFn: async (loanId: number) => {
      const { data, error } = await apiClient.POST("/api/alerts/{loan_id}/dismiss", {
        params: { path: { loan_id: loanId } },
      });
      if (error || !data) {
        throw new Error(extractErrorMessage(error, "Failed to dismiss alert"));
      }
      return data;
    },
    onSuccess: (res) => {
      queryClient.invalidateQueries({ queryKey: ["alerts"] });
      queryClient.invalidateQueries({ queryKey: ["alerts-count"] });
      notifications.show({
        color: "teal",
        title: "Alert dismissed",
        message: `Overdue alert for loan #${res.loan_id} dismissed.`,
      });
    },
    onError: (err: Error) => {
      notifications.show({ color: "red", title: "Dismiss failed", message: err.message });
    },
  });

  const alerts = alertsQuery.data?.alerts ?? [];

  return (
    <Stack gap="md">
      <Group justify="space-between" align="flex-end">
        <div>
          <Title order={2}>Overdue alerts</Title>
          <Text size="sm" c="dimmed">
            Issued loans past their due date. Dismissing clears this specific loan&apos;s alert;
            if the item is borrowed again and later becomes overdue, a new alert appears.
          </Text>
        </div>
        {alertsQuery.data && (
          <Badge color={alertsQuery.data.count > 0 ? "red" : "green"} variant="light" size="lg">
            {alertsQuery.data.count} active
          </Badge>
        )}
      </Group>

      <Card withBorder radius="md" p="md">
        {alertsQuery.isLoading ? (
          <Center py="xl">
            <Loader size="sm" />
          </Center>
        ) : alertsQuery.isError ? (
          <Text c="red" size="sm">
            {(alertsQuery.error as Error).message}
          </Text>
        ) : alerts.length === 0 ? (
          <Text c="dimmed" size="sm" py="md">
            No active overdue alerts.
          </Text>
        ) : (
          <Table.ScrollContainer minWidth={680}>
            <Table striped highlightOnHover>
              <Table.Thead>
                <Table.Tr>
                  <Table.Th>Loan</Table.Th>
                  <Table.Th>Item</Table.Th>
                  <Table.Th>Borrower</Table.Th>
                  <Table.Th>Due date</Table.Th>
                  <Table.Th>Overdue</Table.Th>
                  <Table.Th>Issued at</Table.Th>
                  <Table.Th>Action</Table.Th>
                </Table.Tr>
              </Table.Thead>
              <Table.Tbody>
                {alerts.map((alert) => (
                  <Table.Tr key={alert.loan_id}>
                    <Table.Td>
                      <Anchor component={Link} to={`/loans/${alert.loan_id}`} fw={500}>
                        #{alert.loan_id}
                      </Anchor>
                    </Table.Td>
                    <Table.Td>
                      <Anchor component={Link} to={`/items/${alert.item.id}`}>
                        {alert.item.code} — {alert.item.title}
                      </Anchor>
                    </Table.Td>
                    <Table.Td>
                      {alert.borrower.name}
                      <Text size="xs" c="dimmed">
                        {alert.borrower.email}
                      </Text>
                    </Table.Td>
                    <Table.Td>{alert.due_date}</Table.Td>
                    <Table.Td>
                      <Badge color="red" variant="light">
                        {alert.days_overdue} {alert.days_overdue === 1 ? "day" : "days"}
                      </Badge>
                    </Table.Td>
                    <Table.Td>{formatDateTime(alert.issued_at)}</Table.Td>
                    <Table.Td>
                      <Button
                        size="xs"
                        variant="light"
                        color="gray"
                        loading={
                          dismissMutation.isPending && dismissMutation.variables === alert.loan_id
                        }
                        onClick={() => dismissMutation.mutate(alert.loan_id)}
                      >
                        Dismiss
                      </Button>
                    </Table.Td>
                  </Table.Tr>
                ))}
              </Table.Tbody>
            </Table>
          </Table.ScrollContainer>
        )}
      </Card>
    </Stack>
  );
}
