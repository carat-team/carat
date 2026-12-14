import { authSession, loginErrorMessage } from '@/api/authSession';
import { Button, Card, Container, Input } from '@/components/ui';
import { useForm } from 'react-hook-form';

type SignInValues = {
  email: string;
  password: string;
};

export const SignInPage = () => {
  const {
    clearErrors,
    formState: { errors, isSubmitting },
    handleSubmit,
    register,
    setError,
  } = useForm<SignInValues>({ defaultValues: { email: '', password: '' } });

  const signIn = handleSubmit(async ({ email, password }) => {
    clearErrors('root');
    try {
      await authSession.login(email, password);
    } catch (error) {
      setError('root.server', { message: loginErrorMessage(error) });
    }
  });

  return (
    <main className="min-h-0 flex-1 overflow-y-auto">
      <Container className="flex justify-center py-10 sm:py-16">
        <Card className="w-full max-w-sm">
          <h1 className="mb-6 text-2xl font-semibold">Вход в КАРАТ</h1>
          <form onSubmit={signIn} className="flex flex-col gap-4">
            <Input
              label="Почта"
              type="email"
              autoComplete="username"
              required
              {...register('email')}
            />
            <Input
              label="Пароль"
              type="password"
              autoComplete="current-password"
              required
              {...register('password')}
            />
            {errors.root?.server?.message && (
              <p role="alert" className="text-sm text-red-700">
                {errors.root.server.message}
              </p>
            )}
            <Button type="submit" disabled={isSubmitting}>
              {isSubmitting ? 'Вход…' : 'Войти'}
            </Button>
          </form>
        </Card>
      </Container>
    </main>
  );
};
