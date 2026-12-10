import { Button, Container } from '@/components/ui';
import { IconArrowLeft, IconArrowRight } from '@tabler/icons-react';
import { useLocation } from 'wouter';

type ProductPageFooterProps = {
  prevHref?: string;
  prevLabel?: string;
  nextHref?: string;
  nextLabel?: string;
  onSave?: () => void;
  onSaveAndCheck?: () => void;
  saving: boolean;
  saveLabel?: string;
};

export const ProductPageFooter = ({
  prevHref,
  prevLabel,
  nextHref,
  nextLabel,
  onSave,
  onSaveAndCheck,
  saving,
  saveLabel,
}: ProductPageFooterProps) => {
  const [, navigate] = useLocation();

  return (
    <footer className="mt-auto shrink-0">
      <Container className="flex flex-wrap gap-3">
        {prevHref && (
          <Button
            type="button"
            variant="outline"
            disabled={saving}
            onClick={() => navigate(prevHref)}
          >
            <IconArrowLeft />
            {prevLabel}
          </Button>
        )}
        <div className="ml-auto flex flex-wrap gap-3">
          {onSave && (
            <Button
              type="button"
              variant={nextHref || onSaveAndCheck ? 'outline' : 'primary'}
              onClick={onSave}
              disabled={saving}
            >
              {saving ? 'Сохранение…' : saveLabel}
            </Button>
          )}
          {onSaveAndCheck && (
            <Button type="button" disabled={saving} onClick={onSaveAndCheck}>
              Сохранить и проверить
            </Button>
          )}
          {nextHref && (
            <Button type="button" disabled={saving} onClick={() => navigate(nextHref)}>
              {nextLabel}
              <IconArrowRight />
            </Button>
          )}
        </div>
      </Container>
    </footer>
  );
};
