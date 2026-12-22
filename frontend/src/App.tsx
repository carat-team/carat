import { authSession } from '@/api/authSession';
import { Header } from '@/components/Header';
import { SignInPage } from '@/pages/SignInPage';
import { useSyncExternalStore } from 'react';
import { SignedInApp } from './SignedInApp';

function App() {
  const signedIn = useSyncExternalStore(authSession.subscribe, authSession.isSignedIn);

  return (
    <div className="h-screen flex flex-col">
      {signedIn ? (
        <SignedInApp />
      ) : (
        <>
          <Header />
          <SignInPage />
        </>
      )}
    </div>
  );
}

export default App;
