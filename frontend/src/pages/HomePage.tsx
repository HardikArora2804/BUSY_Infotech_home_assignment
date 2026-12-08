import { Badge, Card, Group, Text, Title } from "@mantine/core";
import { useQuery } from "@tanstack/react-query";
import { apiClient } from "../api/client";

export function HomePage() {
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

  return (
    <Card withBorder radius="md" p="lg" maw={480}>
      <Group justify="space-between" mb="xs">
        <Title order={4}>System Status</Title>
        {healthQuery.isPending && <Badge color="gray">Checking</Badge>}
        {healthQuery.isSuccess && <Badge color="green">Connected</Badge>}
        {healthQuery.isError && <Badge color="red">Offline</Badge>}
      </Group>
      <Text size="sm" c="dimmed">
        {healthQuery.data ? `API status: ${healthQuery.data.status}` : "Waiting for backend /api/healthz..."}
      </Text>
    </Card>
  );
}
