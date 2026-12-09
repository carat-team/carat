import { authSession } from '@/api/authSession';
import { Button, Card, Container, Input } from '@/components/ui';
import { useState, type FormEvent } from 'react';

export const SignInPage = () => {
  const [pending, setPending] = useState(false);
  const [error, setError] = useState('');

  const signIn = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    setPending(true);
    setError('');
    try {
      await authSession.login(String(form.get('email')), String(form.get('password')));
    } catch {
      setError('Не удалось войти. Проверьте почту и пароль и повторите попытку.');
    } finally {
      setPending(false);
    }
  };

  return (
    <main className="min-h-0 flex-1 overflow-y-auto">
      <Container className="flex justify-center py-10 sm:py-16">
        <Card className="w-full max-w-sm">
          <h1 className="mb-6 text-2xl font-semibold">Вход в КАРАТ</h1>
          <form onSubmit={signIn} className="flex flex-col gap-4">
            <Input label="Почта" type="email" name="email" autoComplete="username" required />
            <Input
              label="Пароль"
              type="password"
              name="password"
              autoComplete="current-password"
              required
            />
            {error && (
              <p role="alert" className="text-sm text-red-700">
                {error}
              </p>
            )}
            <Button type="submit" disabled={pending}>
              {pending ? 'Вход…' : 'Войти'}
            </Button>
          </form>
        </Card>
      </Container>
    </main>
  );
};
