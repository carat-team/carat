import { Link } from 'wouter';

export const DraftSavedPage = ({ productId }: { productId?: string }) => (
  <main className="flex flex-col items-start gap-3 p-5">
    <p>Карточка сохранена</p>
    {productId && <Link href={`/product/${productId}/info`}>Вернуться к карточке</Link>}
  </main>
);
