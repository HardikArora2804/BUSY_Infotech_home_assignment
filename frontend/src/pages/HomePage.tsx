import { Badge, Card, Group, Stack, Text, Title } from "@mantine/core";
import { useQuery } from "@tanstack/react-query";
import { apiClient } from "../api/client";
import { useMe } from "../auth/useAuth";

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

  const librarianQuery = useQuery({
    queryKey: ["librarian-check"],
    enabled: user?.role === "librarian",
    queryFn: async () => {
      const { data, error } = await apiClient.GET("/api/librarian-check");
      if (error || !data) {
        throw new Error("Librarian check failed");
      }
      return data;
    },
  });

  return (
    <Stack gap="md" maw={520}>
      <Card withBorder radius="md" p="lg">
        <Title order={4} mb={4}>
          Welcome, {user?.name}
        </Title>
        <Text size="sm" c="dimmed">
          Signed in as {user?.email} ({user?.role}).
        </Text>
      </Card>

      <Card withBorder radius="md" p="lg">
        <Group justify="space-between" mb="xs">
          <Title order={5}>System Status</Title>
          {healthQuery.isPending && <Badge color="gray">Checking</Badge>}
          {healthQuery.isSuccess && <Badge color="green">Connected</Badge>}
          {healthQuery.isError && <Badge color="red">Offline</Badge>}
        </Group>
        <Text size="sm" c="dimmed">
          {healthQuery.data ? `API status: ${healthQuery.data.status}` : "Checking /api/healthz..."}
        </Text>
        {user?.role === "librarian" && (
          <Text size="sm" mt="xs" c={librarianQuery.isSuccess ? "blue" : "dimmed"}>
            {librarianQuery.isSuccess
              ? "Server librarian role check: verified"
              : "Checking librarian permissions..."}
          </Text>
        )}
      </Card>
    </Stack>
  );
}
