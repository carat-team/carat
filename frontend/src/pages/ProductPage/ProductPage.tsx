import { productErrorMessage, productsApi } from '@/api/products';
import { Container } from '@/components/ui';
import { useEffect, useRef, useState } from 'react';
import { FormProvider } from 'react-hook-form';
import { Redirect, Route, Switch, useLocation, useRoute } from 'wouter';
import { ProductPageFooter, ProductStepper } from './components';
import { PRODUCT_STEPS } from './constants';
import { attributesToForm, formToAttributes, photoToForm } from './form/attributes';
import type { ProductFormValues } from './form/types';
import { useProductForm } from './form/useProductForm';

export const ProductPage = ({ productId }: { productId?: string }) => {
  const form = useProductForm();
  const { reset, handleSubmit, formState, setValue } = form;
  const saving = useRef(false);
  const savedProductId = useRef(productId);
  const knownPhotoIds = useRef(new Set<string>());
  const [loading, setLoading] = useState(Boolean(productId));
  const [loadError, setLoadError] = useState('');
  const [saveError, setSaveError] = useState('');
  const [, params] = useRoute('/:step');
  const [, navigate] = useLocation();

  useEffect(() => {
    if (!productId) return;
    const controller = new AbortController();

    productsApi
      .getProduct(productId, controller.signal)
      .then(({ id, attributes, photos }) => {
        if (controller.signal.aborted) return;
        knownPhotoIds.current = new Set(photos.map((photo) => photo.id));
        reset(
          attributesToForm(
            attributes,
            photos.map((photo) => photoToForm(id, photo)),
          ),
        );
      })
      .catch((error: unknown) => {
        if (!controller.signal.aborted) {
          setLoadError(productErrorMessage(error, 'Не удалось загрузить карточку.'));
        }
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false);
      });

    return () => controller.abort();
  }, [productId, reset]);

  const save = async (values: ProductFormValues, runChecks: boolean) => {
    setSaveError('');
    if (values.photos.some((photo) => photo.file && !photo.perspective)) {
      setSaveError('Укажите ракурс для каждого выбранного фото.');
      navigate('/photos');
      return;
    }

    let fallback = 'Не удалось сохранить карточку. Повторите попытку.';
    try {
      const currentId = savedProductId.current;
      const productData = { attributes: formToAttributes(values) };
      const product = currentId
        ? await productsApi.updateProduct(currentId, productData)
        : await productsApi.createProduct(productData);
      savedProductId.current = product.id;

      fallback =
        'Поля карточки сохранены. Не удалось завершить сохранение фотографий. Повторите попытку.';
      for (const [index, photo] of values.photos.entries()) {
        if (photo.stored || !photo.file) continue;
        const added = await productsApi.uploadPhoto(
          product.id,
          photo.file,
          photo.perspective,
          photo.packageId,
        );
        knownPhotoIds.current.add(added.id);
        setValue(`photos.${index}`, photoToForm(product.id, added));
      }

      const retainedIds = new Set(values.photos.map((photo) => photo.stored?.id));
      for (const { id } of product.photos) {
        if (knownPhotoIds.current.has(id) && !retainedIds.has(id)) {
          await productsApi.deletePhoto(product.id, id);
          knownPhotoIds.current.delete(id);
        }
      }

      if (runChecks) {
        fallback = 'Карточка и фотографии сохранены. Не удалось запустить проверки.';
        await productsApi.runChecks(product.id);
        navigate(`~/product/${product.id}/checks`);
      } else {
        navigate(`~/product/${product.id}/saved`);
      }
    } catch (error) {
      setSaveError(productErrorMessage(error, fallback));
    }
  };

  const submit = async (runChecks = false) => {
    if (saving.current) return;
    saving.current = true;
    try {
      await handleSubmit((values) => save(values, runChecks))();
    } finally {
      saving.current = false;
    }
  };

  if (loading) return <p role="status">Загрузка карточки…</p>;
  if (loadError) return <p role="alert">{loadError}</p>;

  const index = PRODUCT_STEPS.findIndex((s) => s.id === params?.step);
  const currentStep = PRODUCT_STEPS[index] ?? PRODUCT_STEPS[0];
  const isFirstStep = index === 0;
  const isLastStep = index === PRODUCT_STEPS.length - 1;
  const prevStep = index > 0 ? PRODUCT_STEPS[index - 1] : null;
  const nextStep = index >= 0 && index < PRODUCT_STEPS.length - 1 ? PRODUCT_STEPS[index + 1] : null;

  let prevHref = '';
  if (isFirstStep) {
    prevHref = '~/';
  } else if (prevStep) {
    prevHref = `/${prevStep.id}`;
  }
  const nextHref = nextStep ? `/${nextStep.id}` : '';

  return (
    <FormProvider {...form}>
      <div key={currentStep.id} className="flex-1 min-h-0 overflow-y-auto">
        <div className="flex min-h-full flex-col gap-4 pb-5">
          <Container className="flex shrink-0 flex-col pt-7 gap-7">
            <div className="flex flex-col gap-2">
              <h1 className="text-3xl font-semibold leading-tight">{currentStep.title}</h1>

              <p className="text-sm text-slate-500">{currentStep.subtitle}</p>
            </div>
            <ProductStepper />
          </Container>

          <Switch>
            {PRODUCT_STEPS.map(({ id, component: Component }) => (
              <Route key={id} path={`/${id}`}>
                <main>
                  <Container>
                    <fieldset disabled={formState.isSubmitting} className="min-w-0">
                      <Component />
                    </fieldset>
                  </Container>
                </main>
              </Route>
            ))}

            {/* Redirect the base URL and unknown steps to the first step. */}
            <Route>
              <Redirect to={`/${PRODUCT_STEPS[0].id}`} replace />
            </Route>
          </Switch>

          {saveError && (
            <Container>
              <p role="alert" className="text-red-700">
                {saveError}
              </p>
            </Container>
          )}
          <ProductPageFooter
            prevHref={prevHref}
            prevLabel={prevStep?.title ?? 'Каталог'}
            nextHref={nextHref}
            nextLabel={nextStep?.title}
            onSave={index >= 0 ? () => submit() : undefined}
            onSaveAndCheck={currentStep.id === 'photos' ? () => submit(true) : undefined}
            saving={formState.isSubmitting}
            saveLabel={isLastStep ? 'Сохранить карточку' : 'Сохранить черновик'}
          />
        </div>
      </div>
    </FormProvider>
  );
};
