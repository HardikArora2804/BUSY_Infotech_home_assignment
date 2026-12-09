import {
  Alert,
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
import { useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { apiClient } from "../api/client";
import { extractErrorMessage, useMe } from "../auth/useAuth";
import {
  CustodiansModal,
  DirectLoanModal,
  ItemFormModal,
  notifyApiError,
} from "../components/ItemModals";
import {
  AvailabilityBadge,
  formatDateTime,
  LoanStatusBadge,
} from "../components/StatusBadges";

export function ItemDetailPage() {
  const { itemId } = useParams();
  const id = Number(itemId);
  const { data: user } = useMe();
  const isLibrarian = user?.role === "librarian";
  const navigate = useNavigate();
  const queryClient = useQueryClient();

  const [editOpen, setEditOpen] = useState(false);
  const [custodiansOpen, setCustodiansOpen] = useState(false);
  const [loanOpen, setLoanOpen] = useState(false);

  const itemQuery = useQuery({
    queryKey: ["item", id],
    enabled: Number.isFinite(id),
    queryFn: async () => {
      const { data, error } = await apiClient.GET("/api/items/{item_id}", {
        params: { path: { item_id: id } },
      });
      if (error || !data) {
        throw new Error(extractErrorMessage(error, "Item not found"));
      }
      return data;
    },
  });

  const requestMutation = useMutation({
    mutationFn: async () => {
      const { data, error } = await apiClient.POST("/api/loans", {
        body: { item_id: id },
      });
      if (error || !data) {
        throw new Error(extractErrorMessage(error, "Could not request item"));
      }
      return data;
    },
    onSuccess: (loan) => {
      queryClient.invalidateQueries({ queryKey: ["item", id] });
      queryClient.invalidateQueries({ queryKey: ["items"] });
      notifications.show({
        color: "green",
        title: "Loan requested",
        message: `Created Loan #${loan.id}.`,
      });
      navigate(`/loans/${loan.id}`);
    },
    onError: (err) => notifyApiError(err, "Could not request item"),
  });

  const actionMutation = useMutation({
    mutationFn: async (action: "archive" | "restore" | "found") => {
      const path =
        action === "archive"
          ? "/api/items/{item_id}/archive"
          : action === "restore"
            ? "/api/items/{item_id}/restore"
            : "/api/items/{item_id}/found";
      const { data, error } = await apiClient.POST(path, {
        params: { path: { item_id: id } },
      });
      if (error || !data) {
        throw new Error(extractErrorMessage(error, `Failed to ${action} item`));
      }
      return data;
    },
    onSuccess: (_data, action) => {
      queryClient.invalidateQueries({ queryKey: ["item", id] });
      queryClient.invalidateQueries({ queryKey: ["items"] });
      queryClient.invalidateQueries({ queryKey: ["custodian-items"] });
      notifications.show({
        color: "green",
        title: "Item updated",
        message: `Action "${action}" succeeded.`,
      });
    },
    onError: (err) => notifyApiError(err, "Failed to update item"),
  });

  if (itemQuery.isPending) {
    return (
      <Center py="xl">
        <Loader />
      </Center>
    );
  }

  if (itemQuery.isError || !itemQuery.data) {
    return (
      <Alert color="red" title="Item unavailable">
        {itemQuery.error instanceof Error ? itemQuery.error.message : "Item not found"}
      </Alert>
    );
  }

  const item = itemQuery.data;
  const isArchived = item.archived_at !== null;
  const isMissing = item.missing_since !== null;
  const isAvailable = item.availability === "available" && !isArchived;

  return (
    <Stack gap="md">
      <Group justify="space-between" align="flex-start">
        <div>
          <Group gap="sm">
            <Title order={3}>
              {item.code} — {item.title}
            </Title>
            <AvailabilityBadge status={item.availability} />
            {isArchived && (
              <Badge color="gray" variant="outline">
                Archived
              </Badge>
            )}
          </Group>
          <Text size="sm" c="dimmed" mt={4}>
            Category: {item.category} · Custodians:{" "}
            {item.custodians.length > 0
              ? item.custodians.map((c) => c.name).join(", ")
              : "Unassigned"}
          </Text>
        </div>

        <Group gap="xs">
          {!isLibrarian && isAvailable && (
            <Button onClick={() => requestMutation.mutate()} loading={requestMutation.isPending}>
              Request item
            </Button>
          )}
          {isLibrarian && (
            <>
              {isAvailable && <Button onClick={() => setLoanOpen(true)}>New loan</Button>}
              {isMissing && (
                <Button color="teal" onClick={() => actionMutation.mutate("found")}>
                  Mark found
                </Button>
              )}
              <Button variant="default" onClick={() => setEditOpen(true)}>
                Edit
              </Button>
              <Button variant="light" onClick={() => setCustodiansOpen(true)}>
                Custodians
              </Button>
              {isArchived ? (
                <Button variant="subtle" onClick={() => actionMutation.mutate("restore")}>
                  Restore
                </Button>
              ) : (
                <Button
                  variant="subtle"
                  color="gray"
                  onClick={() => actionMutation.mutate("archive")}
                >
                  Archive
                </Button>
              )}
            </>
          )}
        </Group>
      </Group>

      <Card withBorder radius="md" p="md">
        <Title order={5} mb="sm">
          {isLibrarian ? "Loan history" : "Your loans for this item"}
        </Title>
        {item.loans.length === 0 ? (
          <Text size="sm" c="dimmed">
            {isLibrarian
              ? "No loans have been recorded for this item yet."
              : "You have no loans for this item."}
          </Text>
        ) : (
          <Table.ScrollContainer minWidth={640}>
            <Table striped highlightOnHover>
              <Table.Thead>
                <Table.Tr>
                  <Table.Th>Loan</Table.Th>
                  {isLibrarian && <Table.Th>Borrower</Table.Th>}
                  <Table.Th>Status</Table.Th>
                  <Table.Th>Requested</Table.Th>
                  <Table.Th>Due date</Table.Th>
                  <Table.Th>Closed</Table.Th>
                </Table.Tr>
              </Table.Thead>
              <Table.Tbody>
                {item.loans.map((loan) => (
                  <Table.Tr key={loan.id}>
                    <Table.Td>
                      <Anchor component={Link} to={`/loans/${loan.id}`} fw={500}>
                        #{loan.id}
                      </Anchor>
                    </Table.Td>
                    {isLibrarian && <Table.Td>{loan.borrower.name}</Table.Td>}
                    <Table.Td>
                      <LoanStatusBadge status={loan.effective_status} />
                    </Table.Td>
                    <Table.Td>{formatDateTime(loan.requested_at)}</Table.Td>
                    <Table.Td>{loan.due_date ?? "—"}</Table.Td>
                    <Table.Td>{formatDateTime(loan.closed_at)}</Table.Td>
                  </Table.Tr>
                ))}
              </Table.Tbody>
            </Table>
          </Table.ScrollContainer>
        )}
      </Card>

      <ItemFormModal opened={editOpen} onClose={() => setEditOpen(false)} item={item} />
      <CustodiansModal
        opened={custodiansOpen}
        onClose={() => setCustodiansOpen(false)}
        item={item}
      />
      <DirectLoanModal
        opened={loanOpen}
        onClose={() => setLoanOpen(false)}
        item={item}
        onCreated={(loanId) => navigate(`/loans/${loanId}`)}
      />
    </Stack>
  );
}
