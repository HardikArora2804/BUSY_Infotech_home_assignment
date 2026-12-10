import {
  Alert,
  Anchor,
  Badge,
  Button,
  Card,
  Center,
  Group,
  Loader,
  Modal,
  Stack,
  Text,
  Textarea,
  TextInput,
  Timeline,
  Title,
} from "@mantine/core";
import { notifications } from "@mantine/notifications";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { Link, useParams } from "react-router-dom";
import { apiClient } from "../api/client";
import type { components } from "../api/schema";
import { extractErrorMessage, useMe } from "../auth/useAuth";
import { notifyApiError } from "../components/ItemModals";
import {
  defaultDueDateInput,
  formatDateTime,
  LoanStatusBadge,
} from "../components/StatusBadges";

type LoanAction = components["schemas"]["LoanAction"];

const ACTION_LABEL: Record<LoanAction, string> = {
  issue: "Issue loan",
  return: "Process return",
  mark_lost: "Mark lost",
  cancel: "Cancel request",
};

const ACTION_COLOR: Record<LoanAction, string> = {
  issue: "blue",
  return: "green",
  mark_lost: "red",
  cancel: "gray",
};

export function LoanDetailPage() {
  const { loanId } = useParams();
  const id = Number(loanId);
  const { data: user } = useMe();
  const isLibrarian = user?.role === "librarian";
  const queryClient = useQueryClient();

  const [pendingAction, setPendingAction] = useState<LoanAction | null>(null);
  const [dueDate, setDueDate] = useState(defaultDueDateInput());
  const [actionNote, setActionNote] = useState("");
  const [standaloneNote, setStandaloneNote] = useState("");

  const loanQuery = useQuery({
    queryKey: ["loan", id],
    enabled: Number.isFinite(id),
    queryFn: async () => {
      const { data, error } = await apiClient.GET("/api/loans/{loan_id}", {
        params: { path: { loan_id: id } },
      });
      if (error || !data) {
        throw new Error(extractErrorMessage(error, "Loan not found"));
      }
      return data;
    },
  });

  const refreshAll = (itemId?: number) => {
    queryClient.invalidateQueries({ queryKey: ["loan", id] });
    queryClient.invalidateQueries({ queryKey: ["loans"] });
    queryClient.invalidateQueries({ queryKey: ["items"] });
    queryClient.invalidateQueries({ queryKey: ["custodian-items"] });
    queryClient.invalidateQueries({ queryKey: ["dashboard"] });
    queryClient.invalidateQueries({ queryKey: ["alerts"] });
    queryClient.invalidateQueries({ queryKey: ["alerts-count"] });
    if (itemId) {
      queryClient.invalidateQueries({ queryKey: ["item", itemId] });
    }
  };

  const transitionMutation = useMutation({
    mutationFn: async (action: LoanAction) => {
      const cleanNote = actionNote.trim() || null;
      if (action === "issue") {
        const { data, error } = await apiClient.POST("/api/loans/{loan_id}/issue", {
          params: { path: { loan_id: id } },
          body: { due_date: dueDate, note: cleanNote },
        });
        if (error || !data) {
          throw new Error(extractErrorMessage(error, "Could not issue loan"));
        }
        return data;
      }
      if (action === "return") {
        const { data, error } = await apiClient.POST("/api/loans/{loan_id}/return", {
          params: { path: { loan_id: id } },
          body: { note: cleanNote },
        });
        if (error || !data) {
          throw new Error(extractErrorMessage(error, "Could not return loan"));
        }
        return data;
      }
      if (action === "mark_lost") {
        const { data, error } = await apiClient.POST("/api/loans/{loan_id}/lost", {
          params: { path: { loan_id: id } },
          body: { note: cleanNote },
        });
        if (error || !data) {
          throw new Error(extractErrorMessage(error, "Could not mark loan lost"));
        }
        return data;
      }
      const { data, error } = await apiClient.POST("/api/loans/{loan_id}/cancel", {
        params: { path: { loan_id: id } },
        body: isLibrarian ? { note: cleanNote } : {},
      });
      if (error || !data) {
        throw new Error(extractErrorMessage(error, "Could not cancel loan"));
      }
      return data;
    },
    onSuccess: (updated, action) => {
      refreshAll(updated.item.id);
      notifications.show({
        color: "green",
        title: "Loan updated",
        message: `${ACTION_LABEL[action]} completed.`,
      });
      setPendingAction(null);
      setActionNote("");
    },
    onError: (err) => notifyApiError(err, "Loan transition failed"),
  });

  const addNoteMutation = useMutation({
    mutationFn: async () => {
      const { data, error } = await apiClient.POST("/api/loans/{loan_id}/notes", {
        params: { path: { loan_id: id } },
        body: { text: standaloneNote.trim() },
      });
      if (error || !data) {
        throw new Error(extractErrorMessage(error, "Could not add note"));
      }
      return data;
    },
    onSuccess: (updated) => {
      refreshAll(updated.item.id);
      setStandaloneNote("");
      notifications.show({
        color: "green",
        title: "Note added",
        message: "Appended to the immutable loan timeline.",
      });
    },
    onError: (err) => notifyApiError(err, "Could not add note"),
  });

  const handleActionSubmit = (event: FormEvent) => {
    event.preventDefault();
    if (pendingAction) {
      transitionMutation.mutate(pendingAction);
    }
  };

  const handleAddNote = (event: FormEvent) => {
    event.preventDefault();
    if (standaloneNote.trim()) {
      addNoteMutation.mutate();
    }
  };

  if (loanQuery.isPending) {
    return (
      <Center py="xl">
        <Loader />
      </Center>
    );
  }

  if (loanQuery.isError || !loanQuery.data) {
    return (
      <Alert color="red" title="Loan unavailable">
        {loanQuery.error instanceof Error ? loanQuery.error.message : "Loan not found"}
      </Alert>
    );
  }

  const loan = loanQuery.data;

  return (
    <Stack gap="md" maw={760}>
      <Group justify="space-between" align="flex-start">
        <div>
          <Group gap="sm">
            <Title order={3}>Loan #{loan.id}</Title>
            <LoanStatusBadge status={loan.effective_status} />
          </Group>
          <Text size="sm" c="dimmed" mt={4}>
            Item:{" "}
            <Anchor component={Link} to={`/items/${loan.item.id}`}>
              {loan.item.code} — {loan.item.title}
            </Anchor>{" "}
            · Borrower: {loan.borrower.name} ({loan.borrower.email})
          </Text>
        </div>

        <Group gap="xs">
          {loan.allowed_actions.map((action) => (
            <Button
              key={action}
              color={ACTION_COLOR[action]}
              onClick={() => {
                setActionNote("");
                setDueDate(defaultDueDateInput());
                setPendingAction(action);
              }}
            >
              {ACTION_LABEL[action]}
            </Button>
          ))}
        </Group>
      </Group>

      <Card withBorder radius="md" p="md">
        <Group gap="xl">
          <div>
            <Text size="xs" c="dimmed">
              Requested
            </Text>
            <Text size="sm">{formatDateTime(loan.requested_at)}</Text>
          </div>
          <div>
            <Text size="xs" c="dimmed">
              Issued
            </Text>
            <Text size="sm">{formatDateTime(loan.issued_at)}</Text>
          </div>
          <div>
            <Text size="xs" c="dimmed">
              Due date
            </Text>
            <Text size="sm">{loan.due_date ?? "—"}</Text>
          </div>
          <div>
            <Text size="xs" c="dimmed">
              Closed
            </Text>
            <Text size="sm">{formatDateTime(loan.closed_at)}</Text>
          </div>
        </Group>
      </Card>

      <Card withBorder radius="md" p="md">
        <Title order={5} mb="md">
          Immutable Timeline
        </Title>
        <Timeline active={loan.events.length - 1} bulletSize={20} lineWidth={2}>
          {loan.events.map((ev) => (
            <Timeline.Item
              key={ev.id}
              title={
                <Group gap="xs">
                  <Badge size="sm" variant="light">
                    {ev.type}
                  </Badge>
                  <Text size="sm" fw={500}>
                    {ev.actor_name}
                  </Text>
                  <Text size="xs" c="dimmed">
                    {formatDateTime(ev.occurred_at)}
                  </Text>
                </Group>
              }
            >
              {ev.note && (
                <Text size="sm" mt={4}>
                  {ev.note}
                </Text>
              )}
            </Timeline.Item>
          ))}
        </Timeline>
      </Card>

      {isLibrarian && (
        <Card withBorder radius="md" p="md">
          <form onSubmit={handleAddNote}>
            <Stack gap="sm">
              <Textarea
                label="Add librarian note"
                placeholder="Condition check, reminder sent, or handoff note"
                value={standaloneNote}
                onChange={(e) => setStandaloneNote(e.currentTarget.value)}
                required
              />
              <Group justify="flex-end">
                <Button
                  type="submit"
                  loading={addNoteMutation.isPending}
                  disabled={!standaloneNote.trim()}
                >
                  Add note
                </Button>
              </Group>
            </Stack>
          </form>
        </Card>
      )}

      <Modal
        opened={pendingAction !== null}
        onClose={() => setPendingAction(null)}
        title={pendingAction ? ACTION_LABEL[pendingAction] : ""}
      >
        <form onSubmit={handleActionSubmit}>
          <Stack gap="sm">
            {pendingAction === "mark_lost" && (
              <Alert color="orange">
                Marking this loan lost will mark {loan.item.code} as Missing until a librarian marks
                it found.
              </Alert>
            )}
            {pendingAction === "issue" && (
              <TextInput
                label="Due date"
                type="date"
                value={dueDate}
                onChange={(e) => setDueDate(e.currentTarget.value)}
                required
              />
            )}
            {(isLibrarian || pendingAction !== "cancel") && (
              <Textarea
                label="Note (optional)"
                placeholder="Optional note for the timeline"
                value={actionNote}
                onChange={(e) => setActionNote(e.currentTarget.value)}
              />
            )}
            <Group justify="flex-end" mt="sm">
              <Button variant="subtle" onClick={() => setPendingAction(null)}>
                Back
              </Button>
              <Button
                type="submit"
                color={pendingAction ? ACTION_COLOR[pendingAction] : "blue"}
                loading={transitionMutation.isPending}
              >
                Confirm
              </Button>
            </Group>
          </Stack>
        </form>
      </Modal>
    </Stack>
  );
}
