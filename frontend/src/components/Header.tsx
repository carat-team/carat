import { Button, Container } from '@/components/ui';
import { Link } from 'wouter';

type HeaderProps = {
  isAdmin?: boolean;
  onSignOut?: () => void;
};

export const Header = ({ isAdmin, onSignOut }: HeaderProps) => {
  return (
    <header className="shrink-0 bg-secondary">
      <Container className="flex min-h-18 flex-wrap items-center gap-x-4 gap-y-2 py-2">
        {/* Logo */}
        <Link href="/" className="flex items-center gap-4">
          <span
            aria-hidden="true"
            className="flex size-10 items-center justify-center rounded-lg bg-primary text-xl font-bold text-secondary"
          >
            К
          </span>

          <span className="text-2xl font-bold text-white">КАРАТ</span>
        </Link>

        {/* Section name */}
        <Link href="/" className="text-sm text-white hover:underline">
          Каталог продукции
        </Link>

        {/* Project information */}
        <div className="ml-auto flex items-center gap-3">
          <span className="hidden text-sm text-gray-200 md:inline">
            MVP · Парфюмерная продукция
          </span>
          {isAdmin && (
            <span className="rounded-full bg-primary px-3 py-1 text-xs font-semibold text-secondary">
              Администратор
            </span>
          )}
          {onSignOut && (
            <Button variant="outline" size="small" type="button" onClick={onSignOut}>
              Выйти
            </Button>
          )}
        </div>
      </Container>
    </header>
  );
};
