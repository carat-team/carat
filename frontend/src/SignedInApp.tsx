import { authSession } from '@/api/authSession';
import { usersApi, type CurrentUser } from '@/api/users';
import { Header } from '@/components/Header';
import { Button, Container } from '@/components/ui';
import { DraftSavedPage, NotFoundPage, ProductListPage, ProductPage } from '@/pages';
import { ProductChecksPage } from '@/pages/ProductChecksPage';
import { useEffect, useState } from 'react';
import { Route, Switch } from 'wouter';

export const SignedInApp = () => {
  const [user, setUser] = useState<CurrentUser>();
  const [failed, setFailed] = useState(false);
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    const controller = new AbortController();
    usersApi
      .getCurrentUser(controller.signal)
      .then((profile) => {
        if (!controller.signal.aborted) setUser(profile);
      })
      .catch(() => {
        if (!controller.signal.aborted) setFailed(true);
      });
    return () => controller.abort();
  }, [attempt]);

  const isAdmin = user?.role === 'admin';
  return (
    <>
      <Header
        isAdmin={isAdmin}
        onSignOut={() => void authSession.logout().catch(() => undefined)}
      />
      {failed && (
        <Container className="flex items-center gap-3 py-3">
          <p role="alert">Не удалось определить роль.</p>
          <Button
            variant="outline"
            type="button"
            onClick={() => {
              setFailed(false);
              setAttempt((value) => value + 1);
            }}
          >
            Повторить
          </Button>
        </Container>
      )}
      {user ? (
        <Switch>
          <Route path="/">
            <ProductListPage isAdmin={isAdmin} />
          </Route>
          <Route path="/product/new/saved">
            <DraftSavedPage />
          </Route>
          <Route path="/product/new" nest>
            <ProductPage />
          </Route>
          <Route path="/product/:id/saved">{({ id }) => <DraftSavedPage productId={id} />}</Route>
          <Route path="/product/:id/checks">
            {({ id }) => <ProductChecksPage isAdmin={isAdmin} key={id} productId={id} />}
          </Route>
          <Route path="/product/:id" nest>
            {({ id }) => <ProductPage key={id} productId={id} />}
          </Route>

          <Route>
            <NotFoundPage />
          </Route>
        </Switch>
      ) : (
        !failed && (
          <p role="status" className="p-5">
            Загрузка профиля…
          </p>
        )
      )}
    </>
  );
};
