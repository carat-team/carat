import { Header } from '@/components/Header';
import { DraftSavedPage, NotFoundPage, ProductListPage, ProductPage } from '@/pages';
import { ProductChecksPage } from '@/pages/ProductChecksPage';
import { Route, Switch } from 'wouter';

function App() {
  return (
    <div className="h-screen flex flex-col">
      <Header />

      <Switch>
        <Route path="/">
          <ProductListPage />
        </Route>
        <Route path="/product/new/saved">
          <DraftSavedPage />
        </Route>
        <Route path="/product/new" nest>
          <ProductPage />
        </Route>
        <Route path="/product/:id/saved">{({ id }) => <DraftSavedPage productId={id} />}</Route>
        <Route path="/product/:id/checks">
          {({ id }) => <ProductChecksPage key={id} productId={id} />}
        </Route>
        <Route path="/product/:id" nest>
          {({ id }) => <ProductPage key={id} productId={id} />}
        </Route>

        <Route>
          <NotFoundPage />
        </Route>
      </Switch>
    </div>
  );
}

export default App;
