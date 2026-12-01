import { Container } from '@/components/ui';
import { Link } from 'wouter';

export const Header = () => {
  return (
    <header className="shrink-0 bg-secondary">
      <Container className="flex h-18 items-center">
        {/* Logo */}
        <Link href="/" aria-label="КАРАТ — главная" className="flex items-center gap-4">
          <span className="flex size-10 items-center justify-center rounded-lg bg-primary text-xl font-bold text-secondary">
            К
          </span>

          <span className="text-2xl font-bold text-white">КАРАТ</span>
        </Link>

        {/* Section name */}
        <Link href="/" className="ml-4 text-sm text-white hover:underline sm:ml-8">
          Каталог продукции
        </Link>

        {/* Project information */}
        <span className="ml-auto hidden text-sm text-gray-200 sm:inline">
          MVP · Парфюмерная продукция
        </span>
      </Container>
    </header>
  );
};
