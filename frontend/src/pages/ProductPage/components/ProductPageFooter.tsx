import { Button, Container } from '@/components/ui';
import { IconArrowLeft, IconArrowRight } from '@tabler/icons-react';
import { useLocation } from 'wouter';

type ProductPageFooterProps = {
  prevHref?: string;
  prevLabel?: string;
  nextHref?: string;
  nextLabel?: string;
  onSave?: () => void;
  onSaveAndChooseChecks?: () => void;
  saving: boolean;
  saveLabel?: string;
};

export const ProductPageFooter = ({
  prevHref,
  prevLabel,
  nextHref,
  nextLabel,
  onSave,
  onSaveAndChooseChecks,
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
              variant={nextHref || onSaveAndChooseChecks ? 'outline' : 'primary'}
              onClick={onSave}
              disabled={saving}
            >
              {saving ? 'Сохранение…' : saveLabel}
            </Button>
          )}
          {onSaveAndChooseChecks && (
            <Button type="button" disabled={saving} onClick={onSaveAndChooseChecks}>
              Сохранить и выбрать проверки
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
