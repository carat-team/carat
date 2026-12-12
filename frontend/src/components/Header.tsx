import { Container } from '@/components/ui';
import { Link } from 'wouter';

export const Header = () => {
  return (
    <header className="shrink-0 bg-secondary">
      <Container className="flex h-18 items-center">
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
        <Link href="/" className="ml-8 text-sm text-white">
          Каталог продукции
        </Link>

        {/* Project information */}
        <span className="ml-auto text-sm text-gray-200">MVP · Парфюмерная продукция</span>
      </Container>
    </header>
  );
};
