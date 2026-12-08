import { Alert, Button, Container, Paper, PasswordInput, Stack, Text, TextInput, Title } from "@mantine/core";
import { useState, type FormEvent } from "react";
import { Navigate, useLocation, useNavigate } from "react-router-dom";
import { useLogin, useMe } from "../auth/useAuth";

export function LoginPage() {
  const me = useMe();
  const login = useLogin();
  const navigate = useNavigate();
  const location = useLocation();

  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");

  const state = location.state as { from?: string; signedOut?: boolean } | null;
  const from = state?.from ?? "/";

  if (me.data && !state?.signedOut) {
    return <Navigate to={from} replace />;
  }

  const handleSubmit = (event: FormEvent) => {
    event.preventDefault();
    login.mutate(
      { email, password },
      {
        onSuccess: () => {
          navigate(from, { replace: true });
        },
      },
    );
  };

  return (
    <Container size={420} my={64}>
      <Paper withBorder shadow="sm" p="xl" radius="md">
        <Title order={3} mb={4}>
          Asset Lending
        </Title>
        <Text size="sm" c="dimmed" mb="lg">
          Sign in with your email and password
        </Text>

        <form onSubmit={handleSubmit}>
          <Stack gap="md">
            {login.isError && (
              <Alert color="red" title="Sign in failed">
                {login.error instanceof Error ? login.error.message : "Invalid email or password"}
              </Alert>
            )}

            <TextInput
              label="Email"
              type="email"
              placeholder="you@example.com"
              value={email}
              onChange={(e) => setEmail(e.currentTarget.value)}
              required
              autoFocus
            />

            <PasswordInput
              label="Password"
              placeholder="Your password"
              value={password}
              onChange={(e) => setPassword(e.currentTarget.value)}
              required
            />

            <Button type="submit" loading={login.isPending} fullWidth>
              Sign in
            </Button>
          </Stack>
        </form>
      </Paper>
    </Container>
  );
}
