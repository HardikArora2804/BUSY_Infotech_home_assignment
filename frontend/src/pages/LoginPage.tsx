import { Container, Paper, Text, Title } from "@mantine/core";

export function LoginPage() {
  return (
    <Container size={420} my={48}>
      <Paper withBorder shadow="xs" p="lg" radius="md">
        <Title order={3} mb="xs">
          Sign in
        </Title>
        <Text size="sm" c="dimmed">
          Authentication form will be wired in Block 1.4.
        </Text>
      </Paper>
    </Container>
  );
}
